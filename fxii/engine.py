"""Scheduled analysis, risk-gated single-command execution and state reconciliation."""
from __future__ import annotations
import json
import logging
import threading
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from .ai import analyze, BudgetExceeded, allowed_actions
from .bridge import Bridge
from .config import load_settings, save_settings, Settings
from .indicators import features
from .monitor import metrics,states,transitions,carry,FRAMES,live_state,trailing_stop
from .news import fetch
from . import fundamental as fs
from .risk import RiskRejected, controls, size_and_stops, validate_quote
from .store import Store

logger=logging.getLogger(__name__)
JST=ZoneInfo('Asia/Tokyo')


class Engine:
    def __init__(self, store=None, bridge=None):
        self.store=store or Store()
        self.bridge=bridge or Bridge()
        self.lock=threading.RLock()
        self.stop_event=threading.Event()
        self.thread=None
        self.last_history_sync=0

    def start(self):
        if self.thread and self.thread.is_alive():return
        self.stop_event.clear()
        self.thread=threading.Thread(target=self._loop,name='fxii-engine',daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout=8)

    def _loop(self):
        while not self.stop_event.is_set():
            try:
                with self.lock:
                    self.poll_ack()
                    if time.time()-self.last_history_sync>=50:
                        new=self.store.import_trades(self.bridge.history())
                        if new:self.store.event('INFO','history',f'Imported {new} closed MT4 positions')
                        snapshot=self.bridge.snapshot()
                        if snapshot:self.store.import_adjustments(snapshot['account'],self.bridge.adjustments(snapshot['account']))
                        self.last_history_sync=time.time()
                    self._schedule()
            except Exception as ex:
                logger.exception('Engine loop')
                self.store.event('ERROR','loop',f'{type(ex).__name__}: {ex}')
            self.stop_event.wait(load_settings().monitor_seconds)

    def _schedule(self):
        now=datetime.now(JST); hm=now.strftime('%H:%M'); date=now.strftime('%Y-%m-%d')
        settings=load_settings()
        # No scheduled API calls on weekends. Quotes still self-check before orders.
        if now.weekday()>=5:return
        # Do not consume an analysis slot before MT4 has a fresh demo quote.
        try:validate_quote(self.bridge.snapshot(),settings,require_tradable=False)
        except (RiskRejected,ValueError,OSError):return
        s=self.bridge.snapshot()
        self.store.record_sample(s,self.bridge.positions())
        self._fundamental_schedule(settings)
        old=json.loads(self.store.get('monitor_states','{}'))
        pending=json.loads(self.store.get('monitor_pending','[]'))
        current=dict(old)
        for tf,seconds in FRAMES.items():
            bars=self.bridge.bars(tf)
            if len(bars)<65: continue
            if tf!='D1' and s['epoch']-bars[-1]['t']>3*seconds: continue
            m=metrics(bars); state=states(m,old.get(tf,{}))
            current[tf]=state
            if tf=='M5':
                price=(s['bid']+s['ask'])/2
                live=live_state(price,m['close'],m,settings.rapid_move_pct)
                for e in transitions(old.get('LIVE',{}),live):pending.append(dict(frame='LIVE',at=time.time(),**e))
                current['LIVE']=live
            for e in transitions(old.get(tf,{}),state):
                pending.append(dict(frame=tf,at=time.time(),**e))
        cv=carry(s)
        if cv['verified']:
            current['carry']={k:('PLUS' if cv[k]>0 else 'MINUS' if cv[k]<0 else 'ZERO') for k in ('buy_per_lot_day','sell_per_lot_day')}
            for e in transitions(old.get('carry',{}),current['carry']):
                pending.append(dict(frame='SWAP',at=time.time(),**e))
        self.store.set('monitor_states',json.dumps(current))
        if settings.auto_manage_positions and settings.auto_trade and not self.store.pending():
            for p in self.bridge.positions():
                b=self.bridge.bars('H1')
                if len(b)>=65 and s['epoch']-b[-1]['t']<=10800:
                    target=trailing_stop(s,p,metrics(b)['atr'],settings.trailing_atr)
                    if target is not None:self._queue('MODIFY',{'account':s['account'],'ticket':p['ticket'],'sl':target,'tp':p['tp']})
        pending=[e for e in pending if time.time()-e['at']<3600][-30:]
        self.store.set('monitor_pending',json.dumps(pending))
        if pending and time.time()-pending[0]['at']>=settings.event_batch_seconds and time.time()-float(self.store.get('monitor_last_ai','0'))>=settings.ai_cooldown_minutes*60:
            fund=self.store.latest_decision('fundamental')
            if not fund or time.time()-fund['at']>fs.MAX_AGE:return
            self.store.set('monitor_last_ai',str(time.time()))
            self.store.set('monitor_trigger',json.dumps(pending))
            self.store.event('INFO','trigger','AI trigger: '+', '.join(f"{e['frame']} {e['indicator']} {e['before']}→{e['after']}" for e in pending)[:1100])
            self.store.set('monitor_pending','[]')
            self._safe_analysis('technical',place_order=True)

    def _fundamental_schedule(self,settings):
        now=time.time()
        state=fs.load(self.store)
        if now-state.get('last_poll',0)>=fs.POLL:
            state['last_poll']=now
            fs.save(self.store,state)
            articles,errors=fetch(settings.rss_urls)
            state=fs.observe(state,articles,time.time())
            state['feed_errors']=errors
            if articles:
                state['last_feed_success']=time.time()
                self.store.set('news_cache',json.dumps(articles,ensure_ascii=False))
            fs.save(self.store,state)
            if errors:self.store.event('WARN','news','; '.join(errors)[:1000])
        now=time.time()
        reason=fs.plan(state,now)
        if not reason:return
        # A failed/partial fetch never fabricates fresh data.
        if now-state.get('last_feed_success',0)>fs.POLL*2:return
        articles=json.loads(self.store.get('news_cache','[]'))
        pending=[a for a in state.get('pending',{}).values() if 0<=now-a['at']<=fs.EVENT_AGE]
        if len(articles)<2:return
        state=fs.attempted(state,now,reason)
        state['last_reason']=reason
        fs.save(self.store,state)
        self.store.event('INFO','fundamental',reason+' analysis: '+str(len(pending))+' important headlines')
        try:
            result=self.run_analysis('fundamental',place_order=False,news_context=(articles,pending,reason))
        except Exception as ex:
            self.store.event('WARN','analysis',f'fundamental skipped: {type(ex).__name__}: {ex}')
            return
        state['pending']={}
        state['last_success']=time.time()
        state['last_events']=pending
        current={k:result[k] for k in ('signal','confidence','risk_flags')}
        current['at']=time.time()
        anchor=state.get('review_anchor')
        reasons=fs.review_reasons(anchor,current,reason,pending,time.time())
        state['last_review_reasons']=reasons
        if reasons:
            events=json.loads(self.store.get('monitor_pending','[]'))
            events.append(dict(frame='NEWS',indicator='fundamental',before=(anchor or {}).get('signal','NONE'),after=current['signal']+' '+','.join(reasons),at=time.time()))
            self.store.set('monitor_pending',json.dumps(events[-30:]))
            state['review_anchor']=current
            self.store.event('INFO','fundamental','Technical review queued: '+','.join(reasons))
        else:
            state['review_anchor']=dict(anchor,at=time.time())
            self.store.event('INFO','fundamental','Technical review skipped: no material change')
        fs.save(self.store,state)

    def poll_ack(self):
        pending=self.store.pending()
        if not pending:return
        ack=self.bridge.ack()
        if ack and ack['id']==pending['id']:
            self.store.finish_command(pending['id'],f"{ack['code']} ticket={ack['ticket']}",ack['ok'])
            self.store.event('INFO' if ack['ok'] else 'WARN','execution',f"Command {pending['id']}: {ack['code']}, ticket={ack['ticket']}")
            if ack['ok'] and pending['kind'] in ('BUY','SELL'):
                self.store.set('last_trade_at',str(time.time()))
        elif time.time()-pending['at']>90:
            # The order may have filled despite missing ACK. Never resend automatically.
            if self.store.get('pending_warning') != str(pending['id']):
                self.store.event('ERROR','execution',f"Command {pending['id']} has no ACK. New commands blocked; inspect MT4 history, then resolve manually.")
                self.store.set('pending_warning',str(pending['id']))

    def _safe_analysis(self,kind,place_order=False):
        try:return self.run_analysis(kind,place_order)
        except Exception as ex:
            self.store.event('WARN','analysis',f'{kind} skipped: {type(ex).__name__}: {ex}')
            return None

    def run_analysis(self,kind,place_order=False,client=None,news_context=None):
        if kind not in ('technical','fundamental'):raise ValueError('Unknown analysis kind')
        with self.lock:
            settings=load_settings()
            s=self.bridge.snapshot()
            validate_quote(s,settings,require_tradable=False)
            if kind=='technical':
                data=features(self.bridge.bars('H1'),self.bridge.bars('H4'),self.bridge.bars('D1'))
                # All candles must be relatively recent; no using an old chart export.
                if s['epoch']-data['H1']['latest_closed']>3*3600:raise RiskRejected('Hourly candle is stale')
                evidence=dict(indicators=data,bid=s['bid'],ask=s['ask'],spread_pips=s['spread_pips'],
                              carry=carry(s),swing_days=settings.swing_days,
                              fundamental=self.store.latest_decision('fundamental'),positions=self.bridge.positions(),
                              triggers=json.loads(self.store.get('monitor_trigger','[]')),
                              short_frames={tf:metrics(b) for tf in ('M5','M15') if len(b:=self.bridge.bars(tf))>=65})
            else:
                if news_context is None:
                    articles,errors=fetch(settings.rss_urls)
                    if articles:self.store.set('news_cache',json.dumps(articles,ensure_ascii=False))
                    if errors:self.store.event('WARN','news','; '.join(errors)[:1000])
                    pending=[];reason='manual'
                else:
                    articles,pending,reason=news_context
                # Prioritize event headlines; deduplicate before the input limit.
                unique={}
                for a in pending+articles:unique.setdefault(fs.title_key(a),a)
                articles=list(unique.values())
                if len(articles)<2:raise RiskRejected('Less than two fresh RSS items; fundamental remains unavailable')
                evidence=dict(as_of=datetime.now(JST).isoformat(),analysis_reason=reason,important_news=pending[:8],headlines=articles[:14],
                              note='News titles and excerpts are not verified full articles',
                              bid=s['bid'],ask=s['ask'],carry=carry(s))
            actions=allowed_actions(kind,evidence.get('positions'))
            result=analyze(self.store,settings,kind,evidence,s['bid'],client=client)
            metadata={'evidence':evidence,'allowed_actions':list(actions),'risk_flags':result['risk_flags'],'usage':result.get('usage',{})}
            self.store.put_decision(kind,result['signal'],result['confidence'],result['reason'],metadata)
            self.store.event('INFO','analysis',f"{kind}: {result['signal']} confidence={result['confidence']:.2f} {result['reason'][:140]}")
            if kind=='technical' and place_order:self._maybe_order(self.bridge.snapshot(),settings,data,result,expected_account=s['account'],expected_positions=evidence['positions'])
            return result

    def _maybe_order(self,s,settings,data,result,*,expected_account=None,expected_positions=None):
        signal=result['signal']
        try:
            validate_quote(s,settings,require_tradable=False)
            positions=self.bridge.positions()
            if expected_account!=s['account'] or expected_positions is None:raise RiskRejected('Missing or changed analysis account')
            def identity(ps):return sorted((p['ticket'],p['side'],p['lots']) for p in ps)
            if identity(positions)!=identity(expected_positions):raise RiskRejected('Position changed during AI analysis')
            if signal not in allowed_actions('technical',positions):raise RiskRejected('Action incompatible with current positions')
            if self.store.pending():raise RiskRejected('Prior order pending')
        except (ValueError,RuntimeError,OSError,KeyError,TypeError) as ex:
            self.store.event('WARN','gate',f'No action: {ex}');return
        if signal=='KEEP':
            self.store.event('INFO','gate','Keep existing position; no order');return
        if signal=='CLOSE':
            if settings.auto_manage_positions and settings.auto_trade and result['confidence']>=settings.min_confidence:
                validate_quote(s,settings)
                if len(positions)==1:self._queue('CLOSE',{'account':s['account'],'ticket':positions[0]['ticket']})
            return
        if signal in ('HOLD','KEEP') or result['confidence']<settings.min_confidence:
            self.store.event('INFO','gate','No entry: low confidence or HOLD');return
        if data['trend'] != ('UP' if signal=='BUY' else 'DOWN'):
            self.store.event('INFO','gate','No entry: H1/H4 trend does not confirm signal');return
        fund=self.store.latest_decision('fundamental')
        if not fund or time.time()-fund['at']>fs.MAX_AGE:
            self.store.event('WARN','gate','No entry: fundamental opinion missing/stale');return
        if any(0<=time.time()-a['at']<=fs.EVENT_AGE for a in fs.load(self.store).get('pending',{}).values()):
            self.store.event('WARN','gate','No entry: important news awaiting fundamental review');return
        try:fund_conversion=json.loads(fund['metadata']).get('evidence',{}).get('carry',{}).get('conversion_version')
        except (ValueError,TypeError,AttributeError):fund_conversion=None
        if fund_conversion!=2:
            self.store.event('WARN','gate','No entry: refresh fundamental after swap unit correction');return
        if fund['signal'] not in ('HOLD',signal):
            self.store.event('INFO','gate','No entry: fundamental opinion contradicts technical');return
        try:
            controls(self.store,s,settings,positions)
            c=carry(s)
            if not c['verified']:raise RiskRejected('Unverified swap conversion')
            order=size_and_stops(s,data['H1']['atr14'],signal,settings)
            daily=c['buy_per_lot_day' if signal=='BUY' else 'sell_per_lot_day']
            if daily<0 and abs(daily)*settings.swing_days*order['lots']>s['equity']*order['risk_pct']/100*.1:
                raise RiskRejected('Negative carry exceeds 10% of planned risk')
            self._queue(signal,order)
        except (RiskRejected,RuntimeError,ValueError) as ex:
            self.store.event('INFO','gate',f'No entry: {ex}')

    def _queue(self,kind,payload):
        id=self.store.command(kind,payload)
        try:self.bridge.write_command(id,kind,payload)
        except Exception as ex:
            # Never retry after a potentially partial write; require operator inspection.
            self.store.event('ERROR','bridge',f'Command {id} write uncertain: {ex}')
            raise
        self.store.event('INFO','command',f'Queued {kind} order id={id}')
        return id

    def manual(self,kind,ticket=0,confirmation=''):
        with self.lock:
            settings=load_settings()
            s=self.bridge.snapshot()
            validate_quote(s,settings)
            positions=self.bridge.positions()
            if kind=='CLOSE':
                target=next((p for p in positions if p['ticket']==ticket),None)
                if not target or confirmation != f'CLOSE {ticket}':raise RiskRejected('Invalid close confirmation or FXII ticket')
                return self._queue('CLOSE',{'account':s['account'],'ticket':ticket,'risk_pct':0})
            if kind not in ('BUY','SELL') or confirmation!=kind:raise RiskRejected('Type BUY or SELL to confirm')
            controls(self.store,s,settings,positions,manual=True)
            data=features(self.bridge.bars('H1'),self.bridge.bars('H4'),self.bridge.bars('D1'))
            if s['epoch']-data['H1']['latest_closed']>3*3600:raise RiskRejected('Stale technical chart data')
            order=size_and_stops(s,data['H1']['atr14'],kind,settings)
            return self._queue(kind,order)

    def update_settings(self,patch:dict):
        writable={'auto_trade','monthly_api_budget_jpy','risk_per_trade_pct','max_risk_per_trade_pct',
                  'daily_loss_limit_pct','max_drawdown_pct','max_spread_pips','min_confidence',
                  'stop_atr_multiplier','take_atr_multiplier','min_reward_risk',
                  'min_minutes_between_trades','technical_times_jst','fundamental_times_jst','monitor_seconds','ai_cooldown_minutes','event_batch_seconds','swing_days','auto_manage_positions','trailing_atr','rapid_move_pct'}
        if not patch or not set(patch).issubset(writable):raise ValueError('Unknown or protected setting')
        with self.lock:
            current=load_settings()
            data=current.model_dump();data.update(patch)
            updated=Settings.model_validate(data)
            save_settings(updated)
            self.store.event('INFO','settings',f"Settings changed: {','.join(patch)}")
            return updated

    def status(self):
        s=None;positions=[];error=None
        try:s=self.bridge.snapshot();positions=self.bridge.positions()
        except Exception as ex:error=str(ex)
        if s is None and error is None:error='MT4 EA has not published a snapshot'
        now=datetime.now(JST)
        budget=load_settings().monthly_api_budget_jpy
        trades,performance=self.store.trades(40)
        return dict(as_of=now.isoformat(),settings=load_settings().model_dump(),
                    mt4=s,positions=positions,closed_trades=trades,performance=performance,bridge_error=error,
                    pending=self.store.pending(),api_budget_jpy=budget,
                    api_estimated_spend_jpy=round(self.store.month_spent(now.strftime('%Y-%m')),2),
                    recent_decisions=self.store.decisions(20),recent_events=self.store.events(60),
                    recent_commands=self.store.commands(30),
                    news=json.loads(self.store.get('news_cache','[]')))

"""Three-pair observation forward test. No command execution on this runtime."""
import json,time
from datetime import datetime
from .engine import Engine,JST
from .config import load_settings
from .portfolio import Observer,inspect,RISK_PCT
from .units import SYMBOLS
from .monitor import states,transitions,live_state
from .fundamental import observe,plan,attempted,review_reasons,POLL,MAX_AGE,EVENT_AGE,load as old_fundamental
from .news import fetch
from .ai import analyze
from .multi_ai import analyze_fundamentals

EXTRA_FEEDS=(
 'https://news.google.com/rss/search?q=Banxico%20OR%20%22Mexican%20peso%22&hl=en-US&gl=US&ceid=US%3Aen',
 'https://news.google.com/rss/search?q=RBA%20OR%20%22Australian%20dollar%22%20OR%20%22China%20economy%22&hl=en-US&gl=US&ceid=US%3Aen',
)
KEY='multi_v030'
def get_state(store):return json.loads(store.get(KEY,'{}'))
def save_state(store,state):store.set(KEY,json.dumps(state,ensure_ascii=False))
def decision_key(kind,symbol):return kind if symbol=='USDJPY' else kind+':'+symbol

class MultiEngine(Engine):
    def bridges(self):
        out={'USDJPY':self.bridge,**{s:Observer(s,self.bridge.path/'observe'/s) for s in SYMBOLS if s!='USDJPY'}}
        from .broker_evidence import AUDUSDObserver
        path=self.bridge.path/'observe'/'AUDUSD'
        if (path/'state.csv').is_file():out['AUDUSD']=AUDUSDObserver(path)
        return out
    def _queue(self,*a,**kw):raise RuntimeError('v0.3.0 observation mode: execution disabled')
    def manual(self,*a,**kw):raise RuntimeError('v0.3.0 observation mode: manual orders disabled')
    def _maybe_order(self,*a,**kw):return None
    def update_settings(self,patch):
        if patch.get('auto_trade') or patch.get('auto_manage_positions'):raise ValueError('v0.3.0 observation mode: execution disabled')
        return super().update_settings(patch)
    def status(self):
        s=super().status()
        s['settings'].update(auto_trade=False,auto_manage_positions=False)
        s['observation_only']=True
        state=get_state(self.store)
        if not s.get('mt4') or state.get('account')!=s['mt4']['account'] or state.get('server')!=s['mt4']['server']:
            s['recent_decisions']=[]
        else:
            s['recent_decisions']=[d for d in s['recent_decisions'] if json.loads(d['metadata']).get('mode')=='observation' and json.loads(d['metadata']).get('account')==s['mt4']['account']]
        return s
    def collect(self):
        try:s=self.bridge.snapshot()
        except (ValueError,OSError):s=None
        if not s or s.get('age_seconds',999)>35:return None,{}
        from .broker_evidence import inspect_audusd
        pairs={k:(inspect_audusd(b,s) if k=='AUDUSD' else inspect(b,s['account'],s['server'])) for k,b in self.bridges().items()}
        from .official_swap import cached,decorate
        snapshot=cached(self.store)
        for p in pairs.values():decorate(p,snapshot,s)
        return s,pairs
    def _schedule(self):
        from .market import market_state,trading,record_health,reason as market_reason
        from .news import OFFICIAL_FEEDS
        settings=load_settings();now=time.time();mode=market_state(self.store,now)
        from .official_swap import refresh
        refresh(self.store,now)
        primary,pairs=self.collect()
        if not pairs:pairs={s:dict(ready=False,error='Primary bridge unavailable') for s in SYMBOLS}
        record_health(self.store,pairs,mode,now)
        from .paper_runtime import tick as paper_tick
        paper_tick(self,primary,pairs,get_state(self.store),settings,mode)
        from .comparison_runtime import tick as comparison_tick
        comparison_tick(self,primary,pairs,get_state(self.store),settings,mode)
        from .demo_transport import poll
        poll(self)
        from .demo_auto import tick as demo_auto_tick
        demo_auto_tick(self,primary,pairs,get_state(self.store),settings,mode)
        from .demo_settlement_capture import tick as settlement_tick
        settlement_tick(self,primary)
        from .strategy_research import tick as research_tick
        try:research_tick(self,primary,pairs,get_state(self.store),settings,mode)
        except Exception as ex:self.store.event('WARN','strategy_research',type(ex).__name__+': '+str(ex)[:200])
        if primary:
            from .pair_history import capture
            capture(self.store,self.bridges(),primary)
            if 'positions' in pairs['USDJPY']:self.store.record_sample(primary,pairs['USDJPY']['positions'])
        state=get_state(self.store)
        if not state:
            prior=old_fundamental(self.store)
            # Honor same-day existing event count and cooldown, but require a new three-pair batch.
            state={k:prior[k] for k in ('last_attempt','event_day','event_count','seen','initialized') if k in prior}
        if primary and (state.get('account')!=primary['account'] or state.get('server')!=primary['server']):
            # Preserve call limits on account change but reset analysis baselines.
            state={k:v for k,v in state.items() if k in ('slot','last_attempt','event_day','event_count','last_poll','seen','initialized')}
            state.update(account=primary['account'],server=primary['server'])
        now=time.time()
        state['market_mode']=mode
        if primary and primary.get('quote_age_seconds',999)<=120:state['last_usd_bid']=primary['bid']
        if now-state.get('last_poll',0)>=(POLL if trading(mode) else 1800):
            state['last_poll']=now;save_state(self.store,state)
            from .economic_calendar import update as update_calendar
            update_calendar(self.store)
            from .ai_quality import ingest_macro_local
            self.store.set('ai_macro_local_status',json.dumps(ingest_macro_local(self.store,now)))
            from .news import fetch_controlled
            articles,errors=fetch_controlled(self.store,[*settings.rss_urls,*EXTRA_FEEDS,*OFFICIAL_FEEDS],market_open=trading(mode))
            unique={a['title'].casefold():a for a in articles}
            articles=list(unique.values())
            state=observe(state,articles,time.time())
            if articles:
                state['last_feed_success']=time.time()
                self.store.set('news_cache',json.dumps(articles,ensure_ascii=False))
            state['feed_errors']=errors
            if errors:self.store.event('WARN','news','; '.join(errors)[:1000])
            save_state(self.store,state)
        # Independent local transitions even when another symbol is unavailable.
        per=state.setdefault('pairs',{})
        for symbol,p in pairs.items():
            if not p['ready']:continue
            x=per.setdefault(symbol,{})
            old=x.get('states',{})
            current={tf:states(m,old.get(tf,{})) for tf,m in p['frames'].items()}
            q=p['quote'];m=p['frames']['M5']
            current['LIVE']=live_state((q['bid']+q['ask'])/2,m['close'],m,settings.rapid_move_pct)
            current['SWAP']={k:('UNKNOWN' if not p['carry'].get('verified') or p.get('swap_diagnostic',{}).get('zero_unverified') else 'PLUS' if p['carry'][k]>0 else 'MINUS' if p['carry'][k]<0 else 'ZERO') for k in ('buy_per_lot_day','sell_per_lot_day')}
            pending=[e for e in x.get('pending',[]) if now-e['at']<3600]
            # Refresh absent or stale technical decisions after recovery even without a transition.
            if now-(x.get('technical') or {}).get('at',0)>7200 and not any(e.get('indicator')=='analysis_freshness' for e in pending):
                pending.append(dict(frame='H1',indicator='analysis_freshness',before='STALE',after='REVIEW',at=now))
            for tf,new in current.items():
                pending.extend(dict(frame=tf,at=now,**e) for e in transitions(old.get(tf,{}),new))
            x.update(states=current,pending=pending[-30:])
        save_state(self.store,state)
        reason=market_reason(state,time.time(),mode)
        identity=primary or ({'account':state['account'],'server':state['server'],'bid':state.get('last_usd_bid',settings.fx_conversion_floor_usd_jpy)} if state.get('account') and state.get('server') else None)
        if reason and identity and time.time()-state.get('last_feed_success',0)<=(2*POLL if trading(mode) else 3600):
            try:self.fundamental_batch(identity,pairs,state,reason)
            except Exception as ex:self.store.event('WARN','multi_fundamental',type(ex).__name__)
        if not trading(mode):return
        # Refresh quote after potentially slow network calls.
        primary,pairs=self.collect()
        if not primary:return
        state=get_state(self.store)
        if state.get('account')!=primary['account'] or state.get('server')!=primary['server']:return
        for symbol in tuple(pairs):
            # Recheck every pair after previous network call.
            primary,pairs=self.collect()
            if not primary or state.get('account')!=primary['account'] or state.get('server')!=primary['server']:return
            if symbol not in pairs:continue
            p=pairs[symbol];x=state.get('pairs',{}).get(symbol,{})
            from .next_policy import meaningful,cooldown
            pending=meaningful(x.get('pending',[]))
            fund=x.get('fundamental')
            now=time.time()
            if not p['ready'] or not fund or now-fund['at']>MAX_AGE or not pending or now-pending[0]['at']<settings.event_batch_seconds or now-x.get('last_technical',0)<cooldown(settings,pending):continue
            x['last_technical']=now;save_state(self.store,state)
            try:
                result=self.technical_pair(primary,p,symbol,pending,fund)
            except Exception as ex:self.store.event('WARN','multi_technical',symbol+': '+str(ex));continue
            x['last_triggers']=pending;x['pending']=[];x['technical']=dict(signal=result['signal'],confidence=result['confidence'],suggested_leverage=result.get('suggested_leverage'),market_direction=result.get('market_direction'),market_assessment=result.get('market_assessment'),at=time.time())
            save_state(self.store,state)
            if settings.ai_quality_review_enabled:
                from .ai_quality_review import auto_review
                auto_review(self.store,primary,settings,symbol,result)
    def fundamental_batch(self,primary,pairs,state,reason,client=None):
        now=time.time();settings=load_settings()
        articles=json.loads(self.store.get('news_cache','[]'))
        pending=[a for a in state.get('pending',{}).values() if 0<=now-a['at']<=EVENT_AGE]
        if len(articles)<2:raise ValueError('Not enough news')
        # Keep a mix of feeds; pending news first; no duplicate full payload.
        unique={}
        from .news_relevance import currencies
        for a in pending+articles:unique.setdefault(a['title'].casefold(),dict(a,currencies=currencies(a)))
        evidence=dict(analysis_type='fundamental',analysis_reason=reason,market_mode=state.get('market_mode','unknown'),swing_days=settings.swing_days,pairs={s:(dict(quote={k:p['quote'][k] for k in ('bid','ask','spread_pips')},carry=dict(p['carry'],zero_unverified=p.get('swap_diagnostic',{}).get('zero_unverified',False)),feed_ready=True) if p['ready'] else dict(feed_ready=False,quote=None,carry=None)) for s,p in pairs.items()},headlines=[{k:a[k] for k in ('source','title','summary','at','official','currencies') if k in a} for a in unique.values()])
        from .strategy_research import ai_carry,context_for_ai
        evidence['cross_market_context']=context_for_ai(self.store,primary,now)
        from . import ai_quality as quality
        evidence['headlines']=quality.balance_headlines(evidence['headlines'],evidence['pairs'],now)
        evidence['quality_market_inputs']=quality.market_inputs(self.store,now)
        from . import quality_phase2 as phase2
        evidence['quality_phase']=phase2.POLICY
        evidence['quality_asof']=now
        for s,p in evidence['pairs'].items():
            if p['feed_ready']:p['carry']=ai_carry(self.store,primary,s,pairs[s],now)
        if reason!='manual':
            state.update(attempted(state,now,reason))
            if reason=='preopen':state['preopen_day']=datetime.now(JST).date().isoformat()
            save_state(self.store,state)
        results,usage,submitted=analyze_fundamentals(self.store,settings,evidence,primary['bid'],client=client)
        for s,result in results.items():
            x=state.setdefault('pairs',{}).setdefault(s,{})
            current=dict(result,at=time.time())
            reasons=review_reasons(x.get('anchor'),current,reason,pending,time.time())
            x['fundamental']=current;x['review_reasons']=reasons
            if reasons:
                x['pending']=(x.get('pending',[])+[dict(frame='NEWS',indicator='fundamental',before=(x.get('anchor') or {}).get('signal','NONE'),after=result['signal']+' '+','.join(reasons),at=time.time())])[-30:]
                x['anchor']=current
            else:x['anchor']=dict(x['anchor'],at=time.time())
            self.store.put_decision(decision_key('fundamental',s),result['signal'],result['confidence'],result['reason'],dict(symbol=s,evidence=submitted,risk_flags=result['risk_flags'],market_direction=result.get('market_direction'),market_assessment=result.get('market_assessment'),usage=usage,account=primary['account'],server=primary['server'],quality_policy=quality.POLICY,**phase2.metadata(result),model=settings.model,mode='observation'))
        state['last_success']=time.time();state['last_reason']=reason
        # Retain unsubmitted event headlines rather than claiming all were reviewed.
        sent={a['title'].casefold() for a in submitted['headlines']}
        state['pending']={k:a for k,a in state.get('pending',{}).items() if a['title'].casefold() not in sent}
        save_state(self.store,state)
        self.store.event('INFO','multi_fundamental',str(len(results))+'-pair '+reason+' complete; one shared API request')
        return results
    def technical_pair(self,primary,p,symbol,pending,fund,client=None):
        settings=load_settings()
        from .next_policy import utc_evidence
        offset=self.bridges()[symbol].clock_offset(primary['account'])
        frames=utc_evidence(p['frames'],offset,time.time())
        from .quality_features import enrich
        extra,long_status=enrich(self.bridges()[symbol],primary,frames,offset,time.time())
        frames.update(extra)
        evidence=dict(symbol=symbol,indicators=frames,clock_offset_seconds=offset,bid=p['quote']['bid'],ask=p['quote']['ask'],carry=dict(p['carry'],zero_unverified=p.get('swap_diagnostic',{}).get('zero_unverified',False)),swing_days=settings.swing_days,positions=p['positions'],fundamental=fund,triggers=pending,risk_pct_plan=RISK_PCT[symbol],mode='observation_only')
        from .strategy_research import ai_carry,context_for_ai
        evidence['carry']=ai_carry(self.store,primary,symbol,p,time.time())
        evidence['cross_market_context']=context_for_ai(self.store,primary,time.time(),symbol)
        from . import ai_quality as quality
        evidence['timeframe_context']=quality.frame_context(frames)
        evidence['long_frame_status']=long_status
        evidence['quality_market_inputs']=quality.market_inputs(self.store,time.time(),symbol)
        from . import quality_phase2 as phase2
        evidence['quality_phase']=phase2.POLICY
        evidence['quality_asof']=time.time()
        # Save exactly the enrichment actually submitted; optional block removed before analyze if too large.
        from .ai import allowed_actions
        wire=lambda:json.dumps({'analysis_type':'technical','allowed_actions':list(allowed_actions('technical',evidence.get('positions'))),'position_context':evidence.get('positions'),'data':evidence},ensure_ascii=False,default=str)
        if len(wire())>settings.max_input_chars:evidence.pop('quality_market_inputs',None)
        if len(wire())>settings.max_input_chars:evidence.pop('cross_market_context',None)
        if len(wire())>settings.max_input_chars:
            for tf in ('MN1','W1'):
                if tf in evidence['indicators']:
                    evidence['indicators'].pop(tf)
                    evidence['long_frame_status'][tf]='confirmed_closed_summary_only'
        result=analyze(self.store,settings,'technical',evidence,primary['bid'],client=client)
        self.store.put_decision(decision_key('technical',symbol),result['signal'],result['confidence'],result['reason'],dict(symbol=symbol,evidence=evidence,risk_flags=result['risk_flags'],suggested_leverage=result.get('suggested_leverage'),market_direction=result.get('market_direction'),market_assessment=result.get('market_assessment'),usage=result['usage'],account=primary['account'],server=primary['server'],quality_policy=quality.POLICY,**phase2.metadata(result),model=settings.model,quality_barriers=dict(sl=p['frames']['H1']['atr']*settings.stop_atr_multiplier,tp=p['frames']['H1']['atr']*settings.take_atr_multiplier),mode='observation'))
        self.store.event('INFO','multi_technical',symbol+' '+result['signal']+' observation only')
        return result
    def run_analysis(self,kind,place_order=False,client=None,news_context=None,symbol='USDJPY'):
        with self.lock:
            primary,pairs=self.collect()
            if not primary or symbol not in pairs:raise ValueError('Primary quote or symbol unavailable')
            state=get_state(self.store)
            if state.get('account')!=primary['account'] or state.get('server')!=primary['server']:raise ValueError('Wait for scheduler account baseline')
            if kind=='fundamental':
                # Fundamental analysis may proceed with missing prices; those are explicit nulls.
                if time.time()-state.get('last_feed_success',0)>2*POLL:raise ValueError('Wait for fresh RSS')
                return self.fundamental_batch(primary,pairs,state,'manual',client)
            from .market import market_state,trading
            if not trading(market_state(self.store,time.time())):raise ValueError('Market closed or unknown')
            if kind!='technical' or not pairs[symbol]['ready']:raise ValueError('Invalid kind or symbol not ready')
            x=state.get('pairs',{}).get(symbol,{})
            fund=x.get('fundamental')
            if not fund or time.time()-fund['at']>MAX_AGE:raise ValueError('Fresh pair fundamental required')
            if time.time()-x.get('last_technical',0)<60:raise ValueError('Recent analysis; duplicate suppressed')
            result=self.technical_pair(primary,pairs[symbol],symbol,[],fund,client)
            x['technical']=dict(signal=result['signal'],confidence=result['confidence'],suggested_leverage=result.get('suggested_leverage'),market_direction=result.get('market_direction'),market_assessment=result.get('market_assessment'),at=time.time())
            x['last_technical']=time.time();save_state(self.store,state)
            return result

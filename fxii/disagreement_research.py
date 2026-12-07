"""Independent prospective paper research. Never dispatch orders or call AI."""
import json,math,statistics
from collections import Counter
from dataclasses import replace
from .quality_phase2 import POLICY as AI_POLICY,RISK_POLICY,forecasts,risk
from .execution_plan import research_plan,TRIAL_RISK,TRIAL_CONFIDENCE
from .manual_swap import DAILY_BASES,cash
from . import profit_trailing as exits

POLICY='disagreement_shadow_v1'
STRATEGIES=('G_FUND','H_TECH','I_HORIZON','J_DIVERGENCE','K_PROPAGATION','L_ADAPTIVE')
FIXED=STRATEGIES[:-1]
PRE_VARIANTS=('PRE-BE','PRE-ATR','PRE-50')
TRAIN,HOLDOUT=30,20
SCHEMA="""
CREATE TABLE IF NOT EXISTS disagreement_events(
 account INTEGER NOT NULL,server TEXT NOT NULL,strategy TEXT NOT NULL,symbol TEXT NOT NULL,side TEXT NOT NULL,hour INTEGER NOT NULL,
 at REAL NOT NULL,bid REAL NOT NULL,ask REAL NOT NULL,eligible INTEGER NOT NULL,reason TEXT NOT NULL,detail TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending',observed REAL,net_bp REAL,stress_bp REAL,
 PRIMARY KEY(account,server,strategy,symbol,side,hour));
CREATE INDEX IF NOT EXISTS disagreement_pending ON disagreement_events(account,server,status,at);
CREATE TABLE IF NOT EXISTS disagreement_pre_exits(
 trade_id INTEGER NOT NULL REFERENCES strategy_trades(id),variant TEXT NOT NULL,atr REAL NOT NULL,
 armed INTEGER NOT NULL DEFAULT 0,peak REAL NOT NULL DEFAULT 0,line REAL,closed REAL,exit REAL,pnl REAL,hypothetical_swap REAL,reason TEXT,
 PRIMARY KEY(trade_id,variant));
CREATE INDEX IF NOT EXISTS disagreement_pre_open ON disagreement_pre_exits(closed,trade_id);
"""
def number(x):return type(x) in (int,float) and math.isfinite(x)

def sign(side):
    if side not in ('BUY','SELL'):raise ValueError('Invalid side')
    return 1 if side=='BUY' else -1

def horizon(v,h,now):
    at=v.get('at')
    if v.get('quality_phase')!=AI_POLICY or not number(at) or not 0<=now-at<min(7200,h*60):
        raise ValueError('Horizon origin missing or expired')
    p=forecasts(v.get('horizon_forecasts'))[str(h)]
    if p['direction']=='UNKNOWN':raise ValueError('Horizon direction unknown')
    return p

def signed(p):return {'BUY':1,'SELL':-1,'NEUTRAL':0}[p['direction']]*p['confidence']

def safe_context(ctx,now):
    for kind in ('fundamental','technical'):
        v=ctx.get(kind,{})
        if v.get('server_verified') is not True:raise ValueError(kind+' server provenance unavailable')
        if v.get('assessment')!='sufficient' or v.get('direction') not in ('BUY','SELL','NEUTRAL'):
            raise ValueError(kind+' context insufficient')
        if not number(v.get('at')) or not 0<=now-v['at']<=7200:raise ValueError(kind+' context stale')
        flags=v.get('risk_flags')
        if not isinstance(flags,list) or any(not isinstance(x,str) or risk(x)>=2 for x in flags):
            raise ValueError(kind+' unresolved/material risk')

def aligned(f,t,h):return abs(f['at']-t['at'])<=min(300,h*60/4)

def regime(p):
    h,m=(p['frames'][k] for k in ('H1','H4'))
    if not all(number(v) for v in (h['atr_ratio'],m['atr_ratio'],h['adx'],m['adx'],h['ema20'],h['ema50'],m['ema20'],m['ema50'])):raise ValueError('Invalid regime evidence')
    if max(h['atr_ratio'],m['atr_ratio'])>1.5:return 'volatile'
    if min(h['adx'],m['adx'])>=25 and (h['ema20']-h['ema50'])*(m['ema20']-m['ema50'])>0:return 'trend'
    return 'range_or_transition'

def quote_after(db,key,symbol,at,now):
    r=db.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at>=? AND at<=? ORDER BY at LIMIT 1',(*key,symbol,at,min(at+120,now))).fetchone()
    if not r or not 0<r['bid']<r['ask']:raise ValueError('Post-decision price evidence unavailable')
    return (r['bid']+r['ask'])/2

def hypothesis(strategy,side,p,ctx,prior,model,c,now,floor,anchor=None):
    safe_context(ctx,now)
    if regime(p)=='volatile':raise ValueError('High volatility')
    f,t=(ctx[k] for k in ('fundamental','technical'))
    h=p['frames']['H1'];sgn=sign(side);atr=h['atr']
    if not number(atr) or atr<=0:raise ValueError('Invalid ATR')
    def require(v):
        if v['direction']!=side or v['confidence']<floor:raise ValueError('Selected forecast direction/confidence insufficient')
    if strategy=='G_FUND':
        v=horizon(f,240,now);require(v)
        return 4,atr,dict(source='fundamental',horizon=240,confidence=v['confidence'])
    if strategy=='H_TECH':
        v=horizon(t,60,now);require(v)
        return 1,atr,dict(source='technical',horizon=60,confidence=v['confidence'])
    if strategy=='I_HORIZON':
        long=horizon(f,240,now);short=horizon(t,60,now)
        if long['direction'] not in ('BUY','SELL') or short['direction'] not in ('BUY','SELL') or long['direction']==short['direction'] or min(long['confidence'],short['confidence'])<floor:
            raise ValueError('No supported cross-horizon opposition')
        if short['direction']==side:return 1,atr,dict(source='short_leg',long=long,short=short)
        early=horizon(t,15,now);require(early)
        if long['direction']!=side:raise ValueError('Recovery direction unavailable')
        return 4,atr,dict(source='recovery_leg',long=long,short=short,early=early)
    if strategy=='J_DIVERGENCE':
        if not aligned(f,t,60):raise ValueError('Same-horizon origins not aligned')
        a,b=horizon(f,60,now),horizon(t,60,now)
        oldf,oldt=(prior.get(k,{}) for k in ('fundamental','technical'))
        prev_at=prior.get('observed_at')
        if not number(prev_at) or not 0<now-prev_at<=3600:raise ValueError('Prior observation expired')
        safe_context(prior,prev_at)
        if not aligned(oldf,oldt,60):raise ValueError('Prior aligned evidence unavailable')
        oa,ob=horizon(oldf,60,prev_at),horizon(oldt,60,prev_at)
        if oa['direction'] not in ('BUY','SELL') or ob['direction'] not in ('BUY','SELL') or oa['direction']==ob['direction'] or min(oa['confidence'],ob['confidence'])<floor:
            raise ValueError('Prior opposition unavailable')
        if (f['at'],t['at'])==(oldf['at'],oldt['at']):raise ValueError('No new AI observation')
        before,after=abs(signed(oa)-signed(ob)),abs(signed(a)-signed(b))
        if before-after<.2 or sgn*(signed(a)+signed(b))<floor or not any(v['direction']==side and v['confidence']>=floor for v in (a,b)):
            raise ValueError('No directional divergence contraction')
        return 1,atr,dict(source='contraction',before=before,after=after,prior_at=prev_at)
    if strategy=='K_PROPAGATION':
        if model and model.get('usable') and number(model.get('close_utc')) and 0<=now-model['close_utc']<=300 and number(model.get('predicted_bp')) and sgn*model['predicted_bp']>0:
            move=sgn*math.expm1(model['predicted_bp']/10000)*h['close']
            return 1,min(atr,move),dict(source='validated_cross_fx',model=model)
        a=horizon(f,60,now);require(a);b=horizon(t,60,now)
        old=prior.get('fundamental',{});prev_at=prior.get('observed_at')
        if not number(prev_at) or not 0<now-prev_at<=3600 or not number(old.get('at')) or not old['at']<f['at'] or not t['at']<f['at']:
            raise ValueError('No fresh fundamental-first transition')
        safe_context(prior,prev_at)
        olda=horizon(old,60,prev_at)
        if olda['direction']==side or b['direction']==side or anchor is None:raise ValueError('No unreflected AI transition')
        if abs((c.bid+c.ask)/2-anchor)>.25*atr:raise ValueError('Price already moved from observed origin')
        return 1,atr,dict(source='fundamental_update_proxy',anchor=anchor,prior_at=prev_at)
    raise ValueError('Unknown shadow hypothesis')

def candidate(strategy,symbol,side,p,ctx,prior,model,c,reference,primary,settings,limits,now,anchor=None,selected=None):
    row=dict(strategy=strategy,symbol=symbol,side=side,eligible=False,policy=POLICY,risk_policy=RISK_POLICY,execution_enabled=False)
    try:
        if not reference or reference['basis'] not in DAILY_BASES:raise ValueError('Daily swap reference unavailable')
        floor=max(TRIAL_CONFIDENCE,settings.min_confidence)
        source=selected if strategy=='L_ADAPTIVE' else strategy
        if source not in FIXED:raise ValueError('Adaptive holdout gate not met')
        hours,move,evidence=hypothesis(source,side,p,ctx,prior,model,c,now,floor,anchor)
        h=p['frames']['H1']
        f,t=(ctx[k] for k in ('fundamental','technical'))
        deadline=(f['at']+14400 if source=='G_FUND' or (source=='I_HORIZON' and hours==4) else t['at']+3600 if source in ('H_TECH','I_HORIZON') else min(f['at'],t['at'])+3600 if source=='J_DIVERGENCE' else model['close_utc']+3600 if evidence['source']=='validated_cross_fx' else f['at']+3600)
        if deadline<=now:raise ValueError('Forecast deadline expired')
        limits=replace(limits,leverage_cap=min(limits.leverage_cap,2 if symbol=='MXNJPY' else 3))
        cap=min(limits.risk_cap,TRIAL_RISK[symbol])
        # Reserve 20% of allowed risk for costs, then check full combined risk.
        limits=replace(limits,risk_cap=cap*.8)
        plan=research_plan(c,limits,side,h['atr'],2,'open',spread_cap_pips=min(2.5,settings.max_spread_pips))
        daily=cash(reference,symbol,side,plan['lots'],c.size,primary)
        downside=max(0,-daily)
        cost=(.01 if symbol.endswith('JPY') else .0001)*c.size*plan['lots']*c.quote_to_jpy
        if plan['planned_loss_jpy']+downside+cost>limits.equity*cap+1e-8:raise ValueError('Combined risk exceeds limit')
        scenario=(.5*move-(c.ask-c.bid))*c.size*plan['lots']*c.quote_to_jpy-downside-cost
        if not number(scenario) or scenario<=0:raise ValueError('Nonpositive stressed price scenario')
        return dict(row,eligible=True,bar=h['t'],plan=plan,hours=hours,exit_target=deadline,daily_swap=daily,score_jpy=scenario,
                    stress_jpy=scenario,regime=regime(p),hypothesis=evidence,selected_strategy=source,
                    reference=reference,settlement_verified=False,stress_cost_jpy=cost,
                    reserved_negative_swap_jpy=downside,confidence_floor=floor)
    except (ValueError,KeyError,TypeError,ArithmeticError) as ex:return dict(row,reason=str(ex))

def selection(db,key,now):
    # First 30 nonoverlapping outcomes per strategy for training; common
    # cutoff at latest training close; next 20 after cutoff for holdout.
    out={}
    for state in ('trend','range_or_transition'):
        samples={}
        for s in FIXED:
            rs=db.execute("""SELECT t.opened,t.detail,v.closed,v.pnl,v.hypothetical_swap
              FROM strategy_trades t JOIN strategy_exit_trials v ON v.trade_id=t.id
              WHERE t.account=? AND t.server=? AND t.strategy=? AND v.variant='TP-00'
              AND t.opened<=? AND json_extract(t.detail,'$.regime')=?
              AND json_extract(t.detail,'$.policy')=? ORDER BY t.opened,t.id""",(*key,s,now,state,POLICY)).fetchall()
            vals=[];until=-math.inf
            for r in rs:
                if r['opened']<until:continue
                # A late-maturing earlier trade must not change the frozen prefix.
                if r['closed'] is None or r['closed']>now:break
                d=json.loads(r['detail'])
                v=(r['pnl']+min(0,r['hypothetical_swap'])-d['stress_cost_jpy'])/d['plan']['planned_loss_jpy']
                vals.append((r['opened'],r['closed'],v));until=r['closed']
            samples[s]=vals
        counts={s:len(v) for s,v in samples.items()}
        result=dict(strategy=None,status='insufficient_independent_samples',counts=counts,train=TRAIN,holdout=HOLDOUT,execution_enabled=False)
        if all(n>=TRAIN for n in counts.values()):
            cut=max(v[TRAIN-1][1] for v in samples.values())
            train={s:[r[2] for r in v[:TRAIN]] for s,v in samples.items()}
            test={s:[r[2] for r in v[TRAIN:] if r[0]>cut][:HOLDOUT] for s,v in samples.items()}
            result['holdout_counts']={s:len(v) for s,v in test.items()}
            if all(len(v)>=HOLDOUT for v in test.values()):
                winner=max(FIXED,key=lambda s:(statistics.mean(train[s]),s))
                mean=statistics.mean(test[winner]);baseline=statistics.mean(statistics.mean(v) for v in test.values())
                result.update(status='holdout_rejected',train_winner=winner,holdout_mean_r=mean,holdout_baseline_r=baseline)
                if statistics.mean(train[winner])>0 and mean>max(0,baseline):result.update(strategy=winner,status='paper_selection_only')
            else:result['status']='common_holdout_not_aligned'
        out[state]=result
    return out

def audit(row,mode,marks,hist,contracts,contexts,reference,limits,settings,openrow,mark_available,enabled,last_trade,now,p=None,prior=None,model=None):
    s,side,strategy=row['symbol'],row['side'],row['strategy']
    ctx=contexts.get(s);f=(ctx or {}).get('fundamental',{});t=(ctx or {}).get('technical',{})
    checks=dict(market=mode=='open',quote=s in marks,closed_history=s in hist,contract=s in contracts,
                ai_context=ctx is not None,swap=bool(reference and reference.get('basis') in DAILY_BASES),
                daily_loss=limits.equity>limits.daily_start*(1-min(3,settings.daily_loss_limit_pct)/100),
                drawdown=limits.equity>limits.high_water*(1-min(8,settings.max_drawdown_pct)/100),
                enabled=bool(enabled),book_flat=openrow is None,mark_available=bool(mark_available),
                cooldown=not last_trade or now-last_trade>=settings.min_minutes_between_trades*60)
    if ctx:
        from .strategy_research import context_blockers
        checks['context_risk']=not context_blockers(ctx)[0]
        checks['ai_same_direction']=all(v.get('direction')==side for v in (f,t)) if strategy=='A_TREND' else None
        checks['macro_not_opposing']=not(f.get('direction')==('SELL' if side=='BUY' else 'BUY') and f.get('confidence',0)>=.65) if strategy!='A_TREND' else None
        checks['confidence']=min(f.get('confidence',0),t.get('confidence',0))>=max(TRIAL_CONFIDENCE,settings.min_confidence) if strategy=='A_TREND' else min(f.get('confidence',0),t.get('confidence',0))>=settings.min_confidence if strategy=='F_PULLBACK' else None
        checks['pullback_ai']=all(v.get('direction') in (side,'NEUTRAL') for v in (f,t)) if strategy=='F_PULLBACK' else None
    if strategy=='F_PULLBACK':checks['pullback_evidence']=prior is not None
    if strategy=='B_LEAD':checks['lead_model']=bool(model and model.get('usable') and sign(side)*model.get('predicted_bp',0)>0)
    if p:
        try:
            h,m=(p['frames'][k] for k in ('H1','H4'));sgn=sign(side)
            checks['volatility']=max(h['atr_ratio'],m['atr_ratio'])<=1.5 if strategy!='A_TREND' else None
            checks['adverse_trend']=not any(v['adx']>=25 and sgn*(v['ema20']-v['ema50'])<0 for v in (h,m)) if strategy!='A_TREND' else None
            checks['ema_alignment']=all(sgn*(v['ema20']-v['ema50'])>0 for v in (h,m)) if strategy=='A_TREND' else None
            if strategy=='C_REVERSAL':
                fast=p['frames']['M15']
                checks['overshoot']=(h['rsi']<=35 and h['close']<=h['bb_lower']) if sgn>0 else (h['rsi']>=65 and h['close']>=h['bb_upper'])
                checks['turn']=sgn*fast['change_pct']>0 and sgn*(fast['macd']-fast['macd_signal'])>0
            if strategy in ('D_CARRY','E_ROLLOVER'):checks['quiet_range']=max(h['adx'],m['adx'])<25 and abs(h['ema20']-h['ema50'])<=h['atr']
        except (ValueError,KeyError,TypeError,ArithmeticError):checks['frame_evidence']=False
    if s in contracts:
        c=contracts[s];checks['spread']=(c.ask-c.bid)/(.01 if s.endswith('JPY') else .0001)<=min(2.5,settings.max_spread_pips)
    if strategy=='E_ROLLOVER':
        checks['rollover_long']=side=='BUY'
        try:
            from .rollover_strategy import window
            window(now);checks['rollover_window']=True
        except (ValueError,KeyError,TypeError,ArithmeticError):checks['rollover_window']=False
    if strategy=='F_PULLBACK' and prior is not None and p:
        try:
            from .pullback_strategy import signal
            signal(side,p['frames'],prior,model if model and model.get('usable') and 0<=now-model.get('close_utc',0)<=300 else None)
            checks['pullback_setup']=True
        except (ValueError,KeyError,TypeError,ArithmeticError):checks['pullback_setup']=False
        if s in contracts:
            try:checks['pullback_quote']=abs((contracts[s].ask+contracts[s].bid)/2-p['frames']['H1']['close'])<=.35*p['frames']['H1']['atr']
            except (ValueError,KeyError,TypeError,ArithmeticError):checks['pullback_quote']=None
    # Record independently checkable gates; dependent checks stay unknown unless reached.
    reason=row.get('reason','')
    checks['dedup']=False if reason=='Signal already simulated' else True if row['eligible'] else None
    checks['combined_risk']=False if reason=='Combined risk exceeds limit' else True if row['eligible'] else None
    checks['stress_scenario']=False if reason in ('Nonpositive unweighted/stress scenario','Pullback price scenario nonpositive','Rollover carry does not cover stressed costs') else True if row['eligible'] else None
    checks['dependent_evaluation']=True if row['eligible'] else None
    return dict(checks=checks,failed=[k for k,v in checks.items() if v is False],first_reason=row.get('reason'),dependent_status='passed' if row['eligible'] else 'not fully evaluated')

def agreement_control(contexts,now,settings):
    rows=[]
    for symbol,ctx in contexts.items():
        for side in ('BUY','SELL'):
            row=dict(strategy='CTRL_AGREE_60',symbol=symbol,side=side,eligible=False,policy=POLICY,execution_enabled=False)
            try:
                safe_context(ctx,now)
                f,t=(ctx[k] for k in ('fundamental','technical'))
                if not aligned(f,t,60):raise ValueError('Same-horizon origins not aligned')
                a,b=horizon(f,60,now),horizon(t,60,now)
                if any(v['direction']!=side or v['confidence']<max(TRIAL_CONFIDENCE,settings.min_confidence) for v in (a,b)):
                    raise ValueError('Agreement control direction/confidence insufficient')
                row['eligible']=True
            except (ValueError,KeyError,TypeError,ArithmeticError) as ex:row['reason']=str(ex)
            rows.append(row)
    return rows

def observe_events(db,key,rows,marks,now,enabled,mode):
    for r in db.execute("SELECT * FROM disagreement_events WHERE account=? AND server=? AND status='pending' AND at<=?",(*key,now-3600)).fetchall():
        due=r['at']+3600;q=marks.get(r['symbol'])
        args=(*key,r['strategy'],r['symbol'],r['side'],r['hour'])
        if now>due+120:
            db.execute("UPDATE disagreement_events SET status='missing',observed=? WHERE account=? AND server=? AND strategy=? AND symbol=? AND side=? AND hour=?",(now,*args))
        elif mode=='open' and q and all(number(v) for v in (q.bid,q.ask)) and 0<q.bid<q.ask:
            entry=r['ask'] if r['side']=='BUY' else r['bid'];price=q.bid if r['side']=='BUY' else q.ask
            bp=sign(r['side'])*(price-entry)/entry*10000
            extra=(.01 if r['symbol'].endswith('JPY') else .0001)/entry*10000
            db.execute("UPDATE disagreement_events SET status='observed',observed=?,net_bp=?,stress_bp=? WHERE account=? AND server=? AND strategy=? AND symbol=? AND side=? AND hour=?",(now,bp,bp-extra,*args))
    if not enabled or mode!='open':return
    for r in rows:
        q=marks.get(r['symbol'])
        if not q or not all(number(v) for v in (q.bid,q.ask)) or not 0<q.bid<q.ask:continue
        db.execute("INSERT OR IGNORE INTO disagreement_events(account,server,strategy,symbol,side,hour,at,bid,ask,eligible,reason,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (*key,r['strategy'],r['symbol'],r['side'],int(now//3600),now,q.bid,q.ask,int(r['eligible']),r.get('reason','eligible'),json.dumps(r,allow_nan=False)))

def register_pre(db,trade_id,atr):
    for v in PRE_VARIANTS:db.execute('INSERT INTO disagreement_pre_exits(trade_id,variant,atr) VALUES(?,?,?)',(trade_id,v,atr))

def pre_advance(side,entry,sl,tp,price,atr,variant,armed=False,peak=0):
    s=sign(side)
    if not number(peak) or peak<0:raise ValueError('Invalid peak')
    if variant not in PRE_VARIANTS or not all(number(v) and v>0 for v in (entry,sl,tp,price,atr)) or s*(entry-sl)<=0 or s*(tp-entry)<=0:raise ValueError('Invalid pre-target exit')
    gain=s*(price-entry);peak=max(0,peak,gain)
    was=bool(armed);threshold=.5*atr if variant=='PRE-BE' else atr
    armed=was or peak>=threshold
    kept=0 if variant=='PRE-BE' else max(0,peak-atr) if variant=='PRE-ATR' else .5*peak
    line=entry+s*kept if armed else None
    reason='SL' if s*(price-sl)<=0 else 'TP' if s*(price-tp)>=0 else 'PRE_TRAIL' if was and s*(price-line)<=0 else None
    return armed,peak,line,reason

def mark_pre(db,key,marks,mode,now):
    if mode not in exits.MODES:return
    for r in db.execute("""SELECT t.*,v.variant,v.atr,v.armed,v.peak FROM disagreement_pre_exits v
        JOIN strategy_trades t ON t.id=v.trade_id WHERE t.account=? AND t.server=? AND v.closed IS NULL""",key).fetchall():
        q=marks.get(r['symbol'])
        try:
            if not q:continue
            q.validate()
            if not math.isclose(q.size,r['size'],rel_tol=1e-9):continue
            s=sign(r['side']);price=q.bid if s>0 else q.ask
            armed,peak,line,reason=pre_advance(r['side'],r['entry'],r['sl'],r['tp'],price,r['atr'],r['variant'],r['armed'],r['peak'])
            if reason is None and now>=r['deadline']:reason='TIME'
            if r['strategy']=='E_ROLLOVER' and reason!='PRE_TRAIL':
                from .rollover_strategy import exit_reason
                reason=exit_reason(r,q,now,reason)
            if reason:
                pnl=s*(price-r['entry'])*q.size*r['lots']*q.quote_to_jpy
                swap=r['daily_swap']*max(0,int((now-r['opened'])//86400))
                if r['strategy']=='E_ROLLOVER':
                    from .rollover_strategy import hypothetical_credit
                    swap=hypothetical_credit(r,now,reason)
                db.execute('UPDATE disagreement_pre_exits SET armed=?,peak=?,line=?,closed=?,exit=?,pnl=?,hypothetical_swap=?,reason=? WHERE trade_id=? AND variant=?',(int(armed),peak,line,now,price,pnl,swap,reason,r['id'],r['variant']))
            else:db.execute('UPDATE disagreement_pre_exits SET armed=?,peak=?,line=? WHERE trade_id=? AND variant=?',(int(armed),peak,line,r['id'],r['variant']))
        except (ValueError,KeyError,TypeError,ArithmeticError):continue

def report(db,key,cycle,books,now):
    new=[b for b in books if b['strategy'] in STRATEGIES]
    for b in new:
        rs=db.execute("SELECT pnl,hypothetical_swap,detail FROM strategy_trades WHERE account=? AND server=? AND strategy=? AND closed IS NOT NULL",(*key,b['strategy'])).fetchall()
        vals=[r['pnl']+min(0,r['hypothetical_swap'])-json.loads(r['detail'])['stress_cost_jpy'] for r in rs]
        losses=-sum(v for v in vals if v<0);gains=sum(v for v in vals if v>0)
        b.update(stress_net_jpy=sum(vals),stress_mean_jpy=statistics.mean(vals) if vals else None,stress_pf=gains/losses if losses else None)
    events=[dict(r) for r in db.execute("""SELECT strategy,eligible,status,COUNT(*) AS count,AVG(net_bp) AS mean_net_bp,AVG(stress_bp) AS mean_stress_bp
      FROM disagreement_events WHERE account=? AND server=? GROUP BY strategy,eligible,status ORDER BY strategy,eligible,status""",key)]
    by_reason=[dict(r) for r in db.execute("SELECT strategy,reason,status,COUNT(*) AS count,AVG(stress_bp) AS mean_stress_bp FROM disagreement_events WHERE account=? AND server=? GROUP BY strategy,reason,status ORDER BY strategy,reason,status",key)]
    by_gate=[dict(r) for r in db.execute("SELECT e.strategy,j.value AS gate,e.status,COUNT(*) AS count,AVG(e.stress_bp) AS mean_stress_bp FROM disagreement_events e,json_each(e.detail,'$.audit.failed') j WHERE e.account=? AND e.server=? GROUP BY e.strategy,j.value,e.status ORDER BY e.strategy,j.value,e.status",key)]
    pre=[dict(r) for r in db.execute("""SELECT t.strategy,v.variant,COUNT(*) AS entries,COUNT(v.closed) AS closed,
      SUM(CASE WHEN v.closed IS NOT NULL AND f.closed IS NOT NULL THEN 1 ELSE 0 END) AS matched,
      SUM(CASE WHEN v.closed IS NOT NULL AND f.closed IS NOT NULL THEN v.pnl-f.pnl ELSE 0 END) AS delta_vs_fixed
      FROM disagreement_pre_exits v JOIN strategy_trades t ON t.id=v.trade_id
      LEFT JOIN strategy_exit_trials f ON f.trade_id=t.id AND f.variant='TP-00'
      WHERE t.account=? AND t.server=? GROUP BY t.strategy,v.variant ORDER BY t.strategy,v.variant""",key)]
    start=max((b['started'] for b in new),default=None)
    common=[]
    if start is not None:
        for r in db.execute("SELECT strategy,COUNT(*) AS closed,SUM(pnl) AS price_pnl,SUM(hypothetical_swap) AS hypothetical_swap FROM strategy_trades WHERE account=? AND server=? AND opened>=? AND closed IS NOT NULL GROUP BY strategy",(*key,start)):
            common.append(dict(r))
    exposure=db.execute("SELECT COUNT(*),COALESCE(SUM(json_extract(detail,'$.plan.notional_jpy')),0),COALESCE(SUM(json_extract(detail,'$.plan.planned_loss_jpy')),0) FROM strategy_trades WHERE account=? AND server=? AND closed IS NULL",key).fetchone()
    rows=cycle.get('shadow_candidates',[])
    return dict(policy=POLICY,execution_enabled=False,strategies=list(STRATEGIES),books=new,
        candidates=rows,eligible=sum(bool(r['eligible']) for r in rows),selection=cycle.get('shadow_selection',{}),errors=cycle.get('shadow_errors',[]),
        audit_failed=dict(Counter(k for r in cycle.get('candidates',[]) for k in r.get('audit',{}).get('failed',[]))),
        counterfactual=events,counterfactual_by_reason=by_reason,counterfactual_by_gate=by_gate,common_start=start,common_closed=common,
        independent_book_exposure=dict(open=exposure[0],sum_notional_jpy=exposure[1],sum_planned_loss_jpy=exposure[2],not_a_combined_account=True),pre_variants=list(PRE_VARIANTS),pre_exits=pre,
        exit_research=exits.report(db,key,STRATEGIES),
        basis='independent paper books; price-only sizing; stress costs hypothetical; 60m quote counterfactual not trades; no promotion')

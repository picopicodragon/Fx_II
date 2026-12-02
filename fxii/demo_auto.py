"""Explicitly armed, single-position Rakuten demo forward test.
No live accounts. No arbitrary order payload from HTTP. No forced test trade.
After the first fill and close, halt until balance/history reconciliation.
"""
import json,math,os,time,sqlite3
from . import demo_transport as transport
from .broker_evidence import contract_from
from .execution_plan import Limits,plan,TRIAL_CONFIDENCE,TRIAL_CAPS,TRIAL_RISK
from .dispatch_envelope import envelope
from .demo_rank import estimate,ordered,scenario

KEY='demo_arm_v2'
POLICIES=('verified_carry','price_only_trial','manual_swap_trial')
def enabled(engine):
    return os.environ.get('FXII_DEMO_EXECUTION')=='1' and engine.store.get('demo_mode_v1','off')=='auto'

def arm(engine,primary,settings,*,policy='verified_carry'):
    if policy not in POLICIES:raise ValueError('Unknown demo ranking policy')
    if policy in ('price_only_trial','manual_swap_trial'):
        from .manual_swap import identity,required
        identity(primary)
        if policy=='manual_swap_trial':required(engine.store,primary)
    if os.environ.get('FXII_DEMO_EXECUTION')!='1':raise ValueError('Process opt-in missing')
    e=transport.evidence(engine,primary)
    if e['version']!=transport.EXECUTOR_VERSION or not e['enabled'] or not e['trade_allowed'] or e['orders']!=0:raise ValueError('Enabled flat demo executor required')
    if settings.virtual_capital_jpy not in (100000,150000):raise ValueError('Test capital must be 100000 or 150000 JPY')
    transport.poll(engine)
    with engine.store.connect() as db:
        from .demo_review import blocked
        if blocked(db):raise ValueError('Previous order requires reconciliation')
    if not math.isfinite(primary['balance']) or primary['balance']<=0:raise ValueError('Invalid balance')
    from .demo_review import loss_budget
    loss_budget(engine.store,primary,settings,time.time())
    engine.store.set(KEY,json.dumps(dict(account=primary['account'],server=primary['server'],balance=primary['balance'],capital=settings.virtual_capital_jpy,at=time.time(),ranking_policy=policy)))
    engine.store.set('demo_rank_v1','{}')
    engine.store.set('demo_block_v2','Armed; waiting for fresh candidate evaluation')
    engine.store.set('demo_mode_v1','auto')

def candidate(engine,primary,pairs,state,settings,symbol,now):
    p=pairs[symbol]
    if not p.get('ready') or p.get('positions')!=[]:raise ValueError('Pair not flat or ready')
    policy=json.loads(engine.store.get(KEY,'{}')).get('ranking_policy','verified_carry')
    if policy not in POLICIES:raise ValueError('Unknown demo ranking policy')
    if policy=='verified_carry':
        if not p.get('carry',{}).get('verified') or p.get('swap_diagnostic',{}).get('zero_unverified') or p.get('swap_diagnostic',{}).get('audit_blocked'):raise ValueError('Carry unknown')
    else:
        from .manual_swap import identity
        identity(primary)
    i,payload,c,r,conf=plan_candidate(engine,primary,pairs,state,settings,symbol,now)
    if policy=='price_only_trial':
        rank=scenario(c,r,payload['side'],conf,None,settings.swing_days)
        rank.update(ranking_policy=policy,settlement_verified=False,swap_included=False)
        if rank['fx_scenario_jpy']<=0:raise ValueError('Nonpositive price-only scenario')
    elif policy=='manual_swap_trial':
        from .manual_swap import required,rank_plan
        ref=required(engine.store,primary,now)
        rank=rank_plan(c,r,payload['side'],conf,ref,primary,settings.swing_days)
        rank.pop('execution_enabled',None)
        rank.update(ranking_policy=policy,swap_included=True,operator_reference=ref)
        if rank['expected_jpy']<=0 or rank['score_jpy']<=0:raise ValueError('Nonpositive manual swap scenario')
        cap=r['equity']*min(TRIAL_RISK[symbol],settings.risk_per_trade_pct/100)
        scenario_loss=r['planned_loss_jpy']+max(0,-rank['swap_jpy'])
        if scenario_loss>cap+1e-8:raise ValueError('SL plus estimated negative swap exceeds risk cap')
        rank['scenario_loss_jpy']=scenario_loss
    else:
        rank=estimate(c,r,payload['side'],conf,p['carry'],settings.swing_days)
        rank.update(ranking_policy=policy,settlement_verified=False,swap_included=True)
        if rank['expected_jpy']<=0 or rank['score_jpy']<=0:raise ValueError('Nonpositive scenario return or carry-weighted score')
    reserve=max(0,-(rank['swap_jpy'] or 0))
    if symbol=='AUDUSD' and reserve:
        from .dispatch_envelope import CONVERSION_BUFFER
        if policy=='manual_swap_trial':
            from .manual_swap import cash
            conservative=dict(primary,ask=primary['ask']*(1+CONVERSION_BUFFER))
            reserve=max(reserve,-cash(ref,symbol,payload['side'],r['lots'],c.size,conservative)*settings.swing_days)
        else:reserve=math.ceil(reserve*(1+CONVERSION_BUFFER))
    bounds=envelope(c,r,payload['side'],r['dispatch_risk_cap'],r['dispatch_gross_cap'],reserve)
    return i,dict(payload,ranking=rank,dispatch_envelope=bounds)

def plan_candidate(engine,primary,pairs,state,settings,symbol,now):
    """Existing risk/provenance checks shared with non-dispatch previews."""
    p=pairs[symbol]
    if not p.get('ready') or p.get('positions')!=[]:raise ValueError('Pair not flat or ready')
    x=state.get('pairs',{}).get(symbol,{})
    t=x.get('technical') or {};f=x.get('fundamental') or {}
    side=t.get('signal')
    if side not in ('BUY','SELL') or f.get('signal')!=side:raise ValueError('AI direction not aligned')
    conf=min(t.get('confidence',0),f.get('confidence',0))
    if not math.isfinite(conf) or not max(TRIAL_CONFIDENCE,settings.min_confidence)<=conf<=1:raise ValueError('AI confidence insufficient')
    h,m=p['frames']['H1'],p['frames']['H4']
    consistent=all(v['ema20']!=v['ema50'] and (v['ema20']>v['ema50'])==(side=='BUY') for v in (h,m))
    if not consistent:raise ValueError('H1/H4 EMA trend inconsistent with AI direction')
    d=engine.store.latest_decision('technical' if symbol=='USDJPY' else 'technical:'+symbol)
    fd=engine.store.latest_decision('fundamental' if symbol=='USDJPY' else 'fundamental:'+symbol)
    for row,decision in ((d,t),(fd,f)):
        if not row or row['signal']!=side or abs(row['at']-decision['at'])>30 or not 0<=now-row['at']<=7200:raise ValueError('Decision record missing or stale')
        if not math.isclose(row['confidence'],decision['confidence'],rel_tol=0,abs_tol=1e-9):raise ValueError('Decision confidence mismatch')
        meta=json.loads(row['metadata'])
        if meta.get('account')!=primary['account'] or meta.get('symbol')!=symbol or meta.get('mode')!='observation':raise ValueError('Decision provenance mismatch')
    if json.loads(d['metadata']).get('suggested_leverage')!=t.get('suggested_leverage'):raise ValueError('Leverage mismatch')
    with engine.store.connect() as db:
        if db.execute('SELECT 1 FROM demo_transport WHERE account=? AND server=? AND symbol=? AND decision_id=?',(primary['account'],primary['server'],symbol,d['id'])).fetchone():raise ValueError('Decision already consumed')
    bridge=engine.bridges()[symbol];q=bridge.snapshot()
    if not q or (q['account'],q['server'])!=(primary['account'],primary['server']):raise ValueError('Quote identity mismatch')
    c=contract_from(bridge,q,primary)
    capital=settings.virtual_capital_jpy
    from .demo_review import loss_budget
    remaining=loss_budget(engine.store,primary,settings,now)
    limits=Limits(capital,primary['free_margin'],capital,capital,capital,minutes_since_trade=settings.min_minutes_between_trades,min_minutes_between_trades=settings.min_minutes_between_trades,leverage_cap=min(settings.portfolio_leverage_cap,(1 if symbol=='MXNJPY' else 2) if max(h['atr_ratio'],m['atr_ratio'])>1.5 else (2 if symbol=='MXNJPY' else 3)),risk_cap=min(settings.risk_per_trade_pct/100,remaining/capital))
    r=plan(c,limits,side,h['atr'],t.get('suggested_leverage'),conf,f['signal'],now-t['at'],now-f['at'],'open',demo=True,margin_verified=True,consistent=consistent,spread_cap_pips=min(2.5,settings.max_spread_pips),demo_trial=True)
    risk_cap=capital*min(TRIAL_RISK[symbol],limits.risk_cap,.03)
    gross_cap=capital*min(TRIAL_CAPS[symbol],limits.leverage_cap,limits.currency_cap,t['suggested_leverage'],5)
    return d['id'],dict(side=side,lots=r['lots'],sl=r['sl'],tp=r['tp'],loss=r['planned_loss_jpy'],equity=capital,notional=r['notional_jpy']),c,dict(r,equity=capital,dispatch_risk_cap=risk_cap,dispatch_gross_cap=gross_cap),conf

def tick(engine,primary,pairs,state,settings,mode):
    if not enabled(engine):return
    # Scheduled pauses issue no lease, and do not erase explicit operator consent.
    # Actual identity conflicts still disarm immediately, even during closure.
    if mode in ('weekend','preopen','maintenance','special_closed'):
        if primary and (primary.get('demo')!=1 or primary.get('server')!=transport.SERVER or primary.get('currency')!='JPY'):
            transport.revoke(engine)
            engine.store.set('demo_block_v2','Rakuten JPY demo required')
            return
        # The 48-hour expiry also revokes consent during scheduled pauses.
        # Do not require a fresh quote during maintenance for this clock check.
        from .manual_swap import active_record,DAILY_BASES
        try:policy=json.loads(engine.store.get(KEY,'{}')).get('ranking_policy')
        except (ValueError,TypeError,AttributeError):policy=None
        if policy=='manual_swap_trial':
            saved=active_record(engine.store,time.time())
            if not saved or saved['value']['basis'] not in DAILY_BASES:
                transport.revoke(engine)
                engine.store.set('demo_block_v2','Manual swap reference expired or unavailable; register and re-arm')
                return
        (engine.bridge.path/'demo_v040'/'arm.txt').unlink(missing_ok=True)
        engine.store.set('demo_block_v2','Scheduled market pause; no orders')
        return
    try:
        e=transport.evidence(engine,primary)
        b=json.loads(engine.store.get(KEY,'{}'))
        policy=b.get('ranking_policy','verified_carry')
        if policy not in POLICIES:raise ValueError('Unknown armed ranking policy')
        if policy in ('price_only_trial','manual_swap_trial'):
            from .manual_swap import identity,required
            identity(primary)
            if policy=='manual_swap_trial':required(engine.store,primary)
        if (b.get('account'),b.get('server'),b.get('capital'))!=(primary['account'],primary['server'],settings.virtual_capital_jpy):raise ValueError('Arm identity changed')
        if e['version']!=transport.EXECUTOR_VERSION or not e['enabled'] or not e['trade_allowed']:raise ValueError('Executor disabled')
        with engine.store.connect() as db:
            if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchone():return
            from .demo_review import blocked
            if blocked(db):raise ValueError('First execution acknowledged; review before further entries')
        if abs(primary['balance']-b['balance'])>.01:raise ValueError('Balance changed')
        if e['orders']!=0:raise ValueError('Account not flat')
        if mode!='open':return
        if (state.get('account'),state.get('server'))!=(primary['account'],primary['server']):return
        if set(pairs)!=set(transport.SYMBOLS) or not all(p.get('ready') and p.get('positions')==[] for p in pairs.values()):
            engine.store.set('demo_block_v2','Incomplete portfolio evidence')
            return
        now=time.time()
        with engine.store.connect() as db:
            last=db.execute("SELECT MAX(created) FROM demo_transport WHERE action='OPEN'").fetchone()[0]
        if last and now-last<settings.min_minutes_between_trades*60:
            remaining=math.ceil((last+settings.min_minutes_between_trades*60-now)/60)
            engine.store.set('demo_block_v2',f'Order attempt cooldown; {remaining} min remaining')
            return
        reasons=[];candidates=[]
        for symbol in transport.SYMBOLS:
            try:
                i,p=candidate(engine,primary,pairs,state,settings,symbol,now)
                candidates.append(dict(symbol=symbol,decision_id=i,payload=p,**p['ranking']))
            except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:reasons.append(symbol+': '+str(ex))
        ranked=ordered(candidates)
        engine.store.set('demo_rank_v1',json.dumps(dict(at=now,ranking_policy=policy,candidates=[{k:v for k,v in x.items() if k!='payload'} | dict(side=x['payload']['side'],lots=x['payload']['lots']) for x in ranked],excluded=reasons),allow_nan=False))
        if ranked:
            best=ranked[0]
            # One attempt per cycle, no lower-ranked fallback after a transport failure.
            if policy in ('price_only_trial','manual_swap_trial'):
                from .demo_settlement_capture import record
                sample=record(engine,primary,now,phase='pre_entry',decision_id=best['decision_id'])
                if policy=='manual_swap_trial':
                    from .manual_swap import required
                    ref=required(engine.store,primary,time.time())
                    if ref!=best['payload']['ranking']['operator_reference'] or sample.get('operator_reference')!=ref:
                        raise ValueError('Manual swap reference changed before dispatch')
            transport.submit(engine,primary,best['symbol'],'OPEN',best['payload'],best['decision_id'])
            engine.store.set('demo_block_v2',best['symbol']+': ranked first; order submitted; waiting for ACK')
            engine.store.event('INFO','demo_execution',best['symbol']+' selected by '+policy+' scenario; score JPY '+str(round(best['score_jpy'],2)))
            return
        engine.store.set('demo_block_v2',' | '.join(reasons)[:1000])
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError,sqlite3.Error) as ex:
        try:transport.revoke(engine)
        finally:
            engine.store.set('demo_block_v2',str(ex))
            engine.store.event('WARN','demo_execution_halt','Demo entry permission revoked: '+type(ex).__name__)

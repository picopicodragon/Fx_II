"""Explicitly armed, single-position Rakuten demo forward test.
No live accounts. No arbitrary order payload from HTTP. No forced test trade.
After the first fill and close, halt until balance/history reconciliation.
"""
import json,math,os,time
from . import demo_transport as transport
from .broker_evidence import contract_from
from .execution_plan import Limits,plan

KEY='demo_arm_v2'
def enabled(engine):
    return os.environ.get('FXII_DEMO_EXECUTION')=='1' and engine.store.get('demo_mode_v1','off')=='auto'

def arm(engine,primary,settings):
    if os.environ.get('FXII_DEMO_EXECUTION')!='1':raise ValueError('Process opt-in missing')
    e=transport.evidence(engine,primary)
    if e['version']!='1.010' or not e['enabled'] or not e['trade_allowed'] or e['orders']!=0:raise ValueError('Enabled flat demo executor required')
    if settings.virtual_capital_jpy not in (100000,150000):raise ValueError('Test capital must be 100000 or 150000 JPY')
    transport.poll(engine)
    with engine.store.connect() as db:
        if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown','acknowledged')").fetchone():raise ValueError('Previous order requires reconciliation')
    if not math.isfinite(primary['balance']) or primary['balance']<=0:raise ValueError('Invalid balance')
    engine.store.set(KEY,json.dumps(dict(account=primary['account'],server=primary['server'],balance=primary['balance'],capital=settings.virtual_capital_jpy,at=time.time())))
    engine.store.set('demo_mode_v1','auto')

def candidate(engine,primary,pairs,state,settings,symbol,now):
    p=pairs[symbol]
    if not p.get('ready') or p.get('positions')!=[]:raise ValueError('Pair not flat or ready')
    if not p.get('carry',{}).get('verified') or p.get('swap_diagnostic',{}).get('zero_unverified'):raise ValueError('Carry unknown')
    x=state.get('pairs',{}).get(symbol,{})
    t=x.get('technical') or {};f=x.get('fundamental') or {}
    side=t.get('signal')
    if side not in ('BUY','SELL') or f.get('signal')!=side:raise ValueError('AI direction not aligned')
    conf=min(t.get('confidence',0),f.get('confidence',0))
    if conf<max(.72,settings.min_confidence):raise ValueError('AI confidence insufficient')
    h,m=p['frames']['H1'],p['frames']['H4']
    consistent=all(v['ema20']!=v['ema50'] and (v['ema20']>v['ema50'])==(side=='BUY') for v in (h,m))
    d=engine.store.latest_decision('technical' if symbol=='USDJPY' else 'technical:'+symbol)
    fd=engine.store.latest_decision('fundamental' if symbol=='USDJPY' else 'fundamental:'+symbol)
    for row,decision in ((d,t),(fd,f)):
        if not row or row['signal']!=side or abs(row['at']-decision['at'])>30 or not 0<=now-row['at']<=7200:raise ValueError('Decision record missing or stale')
        meta=json.loads(row['metadata'])
        if meta.get('account')!=primary['account'] or meta.get('symbol')!=symbol or meta.get('mode')!='observation':raise ValueError('Decision provenance mismatch')
    if json.loads(d['metadata']).get('suggested_leverage')!=t.get('suggested_leverage'):raise ValueError('Leverage mismatch')
    bridge=engine.bridges()[symbol];q=bridge.snapshot()
    if not q or (q['account'],q['server'])!=(primary['account'],primary['server']):raise ValueError('Quote identity mismatch')
    c=contract_from(bridge,q,primary)
    capital=settings.virtual_capital_jpy
    limits=Limits(capital,primary['free_margin'],capital,capital,capital,leverage_cap=min(settings.portfolio_leverage_cap,1 if max(h['atr_ratio'],m['atr_ratio'])>1.5 else 2),risk_cap=settings.risk_per_trade_pct/100)
    r=plan(c,limits,side,h['atr'],t.get('suggested_leverage'),conf,f['signal'],now-t['at'],now-f['at'],'open',demo=True,margin_verified=True,consistent=consistent,spread_cap_pips=min(2.5,settings.max_spread_pips))
    return d['id'],dict(side=side,lots=r['lots'],sl=r['sl'],tp=r['tp'],loss=r['planned_loss_jpy'],equity=capital,notional=r['notional_jpy'])

def tick(engine,primary,pairs,state,settings,mode):
    if not enabled(engine):return
    # Scheduled pauses issue no lease, and do not erase explicit operator consent.
    # Actual identity conflicts still disarm immediately, even during closure.
    if mode in ('weekend','preopen','maintenance','special_closed'):
        if primary and (primary.get('demo')!=1 or primary.get('server')!=transport.SERVER or primary.get('currency')!='JPY'):
            transport.revoke(engine)
            engine.store.set('demo_block_v2','Rakuten JPY demo required')
            return
        (engine.bridge.path/'demo_v040'/'arm.txt').unlink(missing_ok=True)
        engine.store.set('demo_block_v2','Scheduled market pause; no orders')
        return
    try:
        e=transport.evidence(engine,primary)
        b=json.loads(engine.store.get(KEY,'{}'))
        if (b.get('account'),b.get('server'),b.get('capital'))!=(primary['account'],primary['server'],settings.virtual_capital_jpy):raise ValueError('Arm identity changed')
        if e['version']!='1.010' or not e['enabled'] or not e['trade_allowed']:raise ValueError('Executor disabled')
        with engine.store.connect() as db:
            if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchone():return
            if db.execute("SELECT 1 FROM demo_transport WHERE status='acknowledged'").fetchone():raise ValueError('First execution acknowledged; review before further entries')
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
        if last and now-last<max(180,settings.min_minutes_between_trades)*60:return
        reasons=[]
        for symbol in transport.SYMBOLS:
            try:
                i,p=candidate(engine,primary,pairs,state,settings,symbol,now)
                transport.submit(engine,primary,symbol,'OPEN',p,i)
                engine.store.set('demo_block_v2','Order submitted; waiting for ACK')
                return
            except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:reasons.append(symbol+': '+str(ex))
        engine.store.set('demo_block_v2',' | '.join(reasons)[:1000])
    except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:
        transport.revoke(engine)
        engine.store.set('demo_block_v2',str(ex))

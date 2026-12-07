import time
import pytest
from fxii import disagreement_research as d
from fxii.quality_phase2 import POLICY
from fxii.execution_plan import Contract

def ctx(now,f='BUY',t='SELL'):
    def one(side):
        return dict(at=now-10,server_verified=True,quality_phase=POLICY,assessment='sufficient',direction=side,confidence=.8,risk_flags=[],
                    horizon_forecasts={str(h):dict(direction=side,confidence=.8) for h in (15,60,240,1440,10080)})
    return dict(fundamental=one(f),technical=one(t))

def pair():
    return dict(frames={'H1':dict(atr=.1,atr_ratio=1,adx=20,ema20=150,ema50=150,close=150,t=1),
                        'H4':dict(atr_ratio=1,adx=20,ema20=150,ema50=150)})

def contract():
    return Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)

def test_independent_directions_and_horizon():
    now=time.time();x=ctx(now);p=pair();c=contract()
    assert d.hypothesis('G_FUND','BUY',p,x,{},None,c,now,.65)[0]==4
    assert d.hypothesis('H_TECH','SELL',p,x,{},None,c,now,.65)[0]==1
    assert d.hypothesis('I_HORIZON','SELL',p,x,{},None,c,now,.65)[2]['source']=='short_leg'
    x['technical']['horizon_forecasts']['15']['direction']='BUY'
    assert d.hypothesis('I_HORIZON','BUY',p,x,{},None,c,now,.65)[2]['source']=='recovery_leg'
    x['technical']['risk_flags']=['INTERVENTION']
    with pytest.raises(ValueError,match='risk'):d.hypothesis('G_FUND','BUY',p,x,{},None,c,now,.65)

def test_divergence_and_no_future():
    now=time.time();p=pair();c=contract();old=ctx(now-60);old['observed_at']=now-60
    x=ctx(now,'BUY','BUY')
    assert d.hypothesis('J_DIVERGENCE','BUY',p,x,old,None,c,now,.65)[2]['before']>1
    x['technical']['at']=now+1
    with pytest.raises(ValueError):d.hypothesis('J_DIVERGENCE','BUY',p,x,old,None,c,now,.65)

def test_propagation_proxy_and_validated_lead():
    now=time.time();p=pair();c=contract();old=ctx(now-60,'SELL','SELL');old['observed_at']=now-60
    x=ctx(now);x['technical']['at']=now-30
    assert d.hypothesis('K_PROPAGATION','BUY',p,x,old,None,c,now,.65,150)[2]['source']=='fundamental_update_proxy'
    with pytest.raises(ValueError):d.hypothesis('K_PROPAGATION','BUY',p,x,old,None,c,now,.65,149)
    model=dict(usable=True,close_utc=now-1,predicted_bp=5)
    assert d.hypothesis('K_PROPAGATION','BUY',p,x,old,model,c,now,.65)[2]['source']=='validated_cross_fx'

def test_pre_exit_observed_gap_and_sl_priority():
    armed,peak,line,reason=d.pre_advance('BUY',150,149,152,150.2,.1,'PRE-50')
    assert armed and reason is None
    assert d.pre_advance('BUY',150,149,152,150.05,.1,'PRE-50',armed,peak)[3]=='PRE_TRAIL'
    assert d.pre_advance('BUY',150,149,152,148,.1,'PRE-50',armed,peak)[3]=='SL'
    assert d.pre_advance('SELL',150,151,148,147,.1,'PRE-BE')[3]=='TP'

def test_schema_counterfactual_and_selection(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=3600*int(time.time()//3600)+10
    with store.connect() as db:
        assert all(v['strategy'] is None for v in d.selection(db,key,now).values())
        row=dict(strategy='G_FUND',symbol='USDJPY',side='BUY',eligible=False,reason='blocked')
        d.observe_events(db,key,[row],{'USDJPY':contract()},now,True,'open')
        d.observe_events(db,key,[row],{'USDJPY':contract()},now+1,True,'open')
        assert db.execute('SELECT COUNT(*) FROM disagreement_events').fetchone()[0]==1
        d.observe_events(db,key,[],{'USDJPY':contract()},now+3600,True,'open')
        r=db.execute('SELECT status,net_bp,stress_bp FROM disagreement_events').fetchone()
        assert r['status']=='observed' and r['stress_bp']<r['net_bp']<0

def test_new_books_isolated_from_legacy(system,monkeypatch):
    from types import SimpleNamespace
    from fxii import strategy_research as r
    from fxii.config import Settings
    store,b,_=system;q=b.snapshot();now=time.time()
    monkeypatch.setattr(r,'feeds',lambda *a:({},{}))
    monkeypatch.setattr(r,'evidence',lambda *a:({},{}))
    store.set('strategy_research_enabled_v1','true')
    r.tick(SimpleNamespace(store=store,bridge=b),q,{}, {},Settings(),'open',now)
    out=r.report(store,q)
    assert len(out['books'])==6 and len(out['latest']['candidates'])==48
    sh=out['shadow_research']
    assert len(sh['books'])==6 and len(sh['candidates'])==48 and not sh['execution_enabled']
    assert all(not row['eligible'] for row in sh['candidates'])
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_new_entries_and_protection(system,monkeypatch):
    from types import SimpleNamespace
    from dataclasses import replace
    from fxii import strategy_research as r,manual_swap as m,demo_transport
    from fxii.config import Settings
    store,b,_=system;q=b.snapshot();now=time.time();c=contract()
    e=SimpleNamespace(store=store,bridge=b)
    p=pair();p.update(ready=True,positions=[])
    p['frames']['H1'].update(rsi=50,bb_lower=149.9,bb_upper=150.1,bb_middle=150)
    p['frames']['M15']=dict(change_pct=0,macd=0,macd_signal=0)
    monkeypatch.setattr(r,'feeds',lambda *a:({'USDJPY':c},{'USDJPY':c}))
    monkeypatch.setattr(r,'evidence',lambda *a:({'USDJPY':{3600:150}},{'USDJPY':(int(now//3600)*3600,3600,150)}))
    monkeypatch.setattr(r,'ai_context',lambda *a:ctx(now))
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Order from research'))
    m.register(store,q,dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='1',sell='-1') for s in r.SYMBOLS}),now)
    store.set('strategy_research_enabled_v1','true')
    state=dict(account=q['account'],server=q['server'])
    r.tick(e,q,{'USDJPY':p},state,Settings(),'open',now)
    sh=r.report(store,q)['shadow_research']
    assert next(b for b in sh['books'] if b['strategy']=='G_FUND')['open']==1
    assert next(b for b in sh['books'] if b['strategy']=='H_TECH')['open']==1
    with store.connect() as db:
        trade=db.execute("SELECT * FROM strategy_trades WHERE strategy='G_FUND'").fetchone()
        assert db.execute('SELECT COUNT(*) FROM strategy_exit_trials WHERE trade_id=?',(trade['id'],)).fetchone()[0]==11
        assert db.execute('SELECT COUNT(*) FROM disagreement_pre_exits WHERE trade_id=?',(trade['id'],)).fetchone()[0]==3
        assert trade['deadline']<=now+14400
    store.set('strategy_research_enabled_v1','false')
    c=replace(c,bid=trade['sl']-.001,ask=trade['sl']+.004)
    r.tick(e,q,{'USDJPY':p},state,Settings(),'open',now+5)
    with store.connect() as db:
        assert db.execute('SELECT closed FROM strategy_trades WHERE id=?',(trade['id'],)).fetchone()[0] is not None
        assert {v[0] for v in db.execute('SELECT reason FROM disagreement_pre_exits WHERE trade_id=?',(trade['id'],))}=={'SL'}
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_adaptive_chronological_holdout(system):
    import json
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=time.time()
    with store.connect() as db:
        for s in d.FIXED:
            for i in range(50):
                at=now-100000+i*1000
                detail=json.dumps(dict(policy=d.POLICY,regime='trend',stress_cost_jpy=1,plan=dict(planned_loss_jpy=100)))
                cur=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail,closed,pnl) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,s,'USDJPY','BUY',i,at,at+100,150,.01,100000,149,151,0,detail,at+100,10))
                pnl=20 if s=='G_FUND' else 5
                db.execute("INSERT INTO strategy_exit_trials(trade_id,variant,atr,closed,pnl,hypothetical_swap) VALUES(?,'TP-00',.1,?,?,0)",(cur.lastrowid,at+100,pnl))
        assert d.selection(db,key,now)['trend']['strategy']=='G_FUND'
        assert d.selection(db,key,now-90000)['trend']['strategy'] is None

def test_shadow_error_does_not_rollback_legacy(system,monkeypatch):
    from types import SimpleNamespace
    from fxii import strategy_research as r
    from fxii.config import Settings
    store,b,_=system;q=b.snapshot();now=time.time()
    monkeypatch.setattr(r,'feeds',lambda *a:({},{}))
    monkeypatch.setattr(r,'evidence',lambda *a:({},{}))
    monkeypatch.setattr(d,'observe_events',lambda *a:(_ for _ in ()).throw(ValueError('injected')))
    store.set('strategy_research_enabled_v1','true')
    r.tick(SimpleNamespace(store=store,bridge=b),q,{}, {},Settings(),'open',now)
    out=r.report(store,q)
    assert len(out['books'])==6 and len(out['latest']['candidates'])==48
    assert out['shadow_research']['errors'] and 'injected' in out['shadow_research']['errors'][0]

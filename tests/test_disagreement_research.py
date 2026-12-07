import time
import pytest
from fxii import disagreement_research as d
from fxii.quality_phase2 import POLICY
from fxii.execution_plan import Contract

def ctx(now,f='BUY',t='SELL'):
    def one(side):
        return dict(at=now-10,quality_phase=POLICY,assessment='sufficient',direction=side,confidence=.8,risk_flags=[],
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

import json,time
from datetime import datetime
from types import SimpleNamespace
import pytest
from fxii import manual_swap as m,demo_auto as a,demo_transport as t,demo_settlement_capture as sc
from fxii.config import Settings
from fxii.execution_plan import Contract
from fxii.official_swap import JST

NOW=datetime(2026,11,30,12,tzinfo=JST).timestamp()
def ref(now=NOW,basis='confirmed_daily',buy='135',sell='-140'):
    return dict(date=m.day(now),basis=basis,pairs={s:dict(buy=buy if s!='AUDUSD' else '0.01',sell=sell if s!='AUDUSD' else '-0.31') for s in m.CURRENCIES})
def setup(system,monkeypatch):
    store,b,_=system;q=b.snapshot();e=SimpleNamespace(store=store,bridge=b)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *args:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    return e,q
def fake_plan(*args):
    s=args[-2]
    c=Contract(s,150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    r=dict(tp=151.005,sl=149.405,lots=.01,planned_loss_jpy=600,equity=150000,dispatch_risk_cap=1500,dispatch_gross_cap=300000)
    return 1,dict(side='BUY',lots=.01,sl=r['sl'],tp=r['tp'],loss=600,equity=150000,notional=150005),c,r,.7
def test_history_and_draft(system):
    store,b,_=system;q=b.snapshot()
    m.register(store,q,ref(NOW-2*86400,basis='assume_daily',buy='999'),NOW-2*86400)
    m.register(store,q,ref(NOW-86400,buy='100'),NOW-86400)
    m.register(store,q,ref(NOW-86400,buy='110'),NOW-86400+1)
    m.register(store,q,ref(),NOW)
    x=m.history_view(store,q,NOW)
    assert x['eligible'] and x['history_days']==3 and x['previous']['date']==m.day(NOW-86400)
    assert x['averages']['7']['count']==2 and x['averages']['7']['pairs']['USDJPY']['buy']==122.5
    assert x['changes']['USDJPY']['buy']['delta']==25
    assert x['changes']['USDJPY']['buy']['confirmed_basis']
    assert m.history_view(store,q,NOW+86400)['reference']==ref()
    y=m.history_view(store,q,NOW+48*3600)
    assert y['reference'] is None and y['draft']==ref() and not y['eligible']
    assert m.history_view(store,dict(q,account=q['account']+1),NOW)['draft'] is None
    store.set(m.KEY,'{}')
    assert m.history_view(store,q,NOW)['reference'] is None
    with store.connect() as db:assert db.execute('SELECT COUNT(*) FROM manual_swap_history').fetchone()[0]==4
@pytest.mark.parametrize('basis',['confirmed_daily','assume_daily'])
def test_manual_trial_candidate(system,monkeypatch,basis):
    e,q=setup(system,monkeypatch);now=time.time()
    with pytest.raises(ValueError,match='Current manual'):a.arm(e,q,Settings(),policy='manual_swap_trial')
    m.register(e.store,q,ref(now,basis='unknown'),now)
    with pytest.raises(ValueError,match='Current manual'):a.arm(e,q,Settings(),policy='manual_swap_trial')
    value=ref(now,basis=basis);m.register(e.store,q,value,now)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(a,'plan_candidate',fake_plan)
    p={'USDJPY':dict(ready=True,positions=[],carry={'verified':False},swap_diagnostic={'audit_blocked':True})}
    _,x=a.candidate(e,q,p,{},Settings(),'USDJPY',now)
    r=x['ranking']
    assert r['swap_jpy']==13*Settings().swing_days and r['operator_reference']==value
    assert r['score_jpy']==pytest.approx(r['fx_scenario_jpy']+3*r['swap_jpy'])
    assert not r['settlement_verified'] and r['ranking_policy']=='manual_swap_trial'
    with pytest.raises(ValueError,match='Current manual'):a.candidate(e,q,p,{},Settings(),'USDJPY',now+48*3600)
    with pytest.raises(ValueError):a.arm(e,dict(q,demo=0),Settings(),policy='manual_swap_trial')
def test_no_fallback_and_preentry(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time();value=ref(now)
    m.register(e.store,q,value,now);a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(a,'plan_candidate',fake_plan)
    pairs={s:dict(ready=True,positions=[],carry={'verified':False},swap_diagnostic={'audit_blocked':True}) for s in t.SYMBOLS}
    calls=[]
    def record(*args,**kw):
        calls.append('baseline')
        return {'operator_reference':value}
    def submit(*args):
        calls.append('submit')
        assert args[4]['ranking']['operator_reference']==value
    monkeypatch.setattr(sc,'record',record);monkeypatch.setattr(t,'submit',submit)
    state=dict(account=q['account'],server=q['server'])
    a.tick(e,q,pairs,state,Settings(),'open')
    assert calls==['baseline','submit']
    e.store.set(m.KEY,'{}');calls.clear()
    a.tick(e,q,pairs,state,Settings(),'open')
    assert not calls and not a.enabled(e)
def test_negative_swap_risk(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time()
    m.register(e.store,q,ref(now,buy='-1000'),now)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    def plan(*args):
        i,p,c,r,conf=fake_plan(*args);r.update(planned_loss_jpy=1450,tp=155.005)
        return i,p,c,r,conf
    monkeypatch.setattr(a,'plan_candidate',plan)
    p={'USDJPY':dict(ready=True,positions=[],carry={'verified':False})}
    with pytest.raises(ValueError,match='risk cap'):a.candidate(e,q,p,{},Settings(risk_per_trade_pct=1), 'USDJPY',now)
def test_manual_capture(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time()
    value=ref(now);m.register(e.store,q,value,now)
    def sample(bridge):
        return dict(account=q['account'],server=q['server'],currency='JPY',balance=q['balance'],pairs={'USDJPY':dict(positions=[],history=[])},balance_adjustments=[],settlement_verified=False)
    monkeypatch.setattr(sc,'capture',sample)
    sc.record(e,q,now,phase='pre_entry',decision_id=1)
    with e.store.connect() as db:
        db.execute("INSERT INTO demo_transport(account,server,symbol,action,created,expires,status,payload,decision_id) VALUES(?,?,?,?,?,?,?,?,?)",
                   (q['account'],q['server'],'USDJPY','OPEN',now,now+15,'acknowledged',json.dumps(dict(ranking=dict(ranking_policy='manual_swap_trial',operator_reference=value))),1))
    sc.tick(e,q,now+1)
    assert sc.status(e.store,q)['samples']==2
    assert sc.status(e.store,q)['new_adjustment_total_jpy']=='0'
    assert not sc.status(e.store,q)['settlement_verified']
    with e.store.connect() as db:
        data=json.loads(db.execute('SELECT data FROM demo_settlement_evidence ORDER BY id LIMIT 1').fetchone()[0])
    assert data['operator_reference']==value

def test_transport_rejects_changed_reference(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time();value=ref(now)
    m.register(e.store,q,value,now);a.arm(e,q,Settings(),policy='manual_swap_trial')
    m.register(e.store,q,ref(now,buy='136'),now)
    p=dict(ranking=dict(ranking_policy='manual_swap_trial',operator_reference=value))
    with pytest.raises(ValueError,match='reference mismatch'):t.submit(e,q,'USDJPY','OPEN',p,1)
    assert not (e.bridge.path/'demo_v040'/'command.csv').exists()

def test_authenticated_manual_mode(system,monkeypatch):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    e,q=setup(system,monkeypatch)
    monkeypatch.setattr(webapp,'engine',MultiEngine(e.store,e.bridge))
    monkeypatch.setattr(t,'submit',lambda *args:pytest.fail('Unexpected dispatch'))
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    url='/api/execution/demo-auto'
    body=dict(enabled=True,confirmation='RAKUTEN DEMO MANUAL SWAP TRIAL')
    assert client.post(url,headers=headers,json=body).status_code==409
    value=ref(time.time())
    response=client.post('/api/swap-reference',headers=headers,json=value)
    assert response.status_code==200 and response.json()['eligible']
    assert not a.enabled(webapp.engine)
    assert client.post(url,headers=headers,json=body).status_code==200
    assert a.enabled(webapp.engine)
    assert t.status(webapp.engine,q)['ranking_policy']=='manual_swap_trial'
    assert client.post('/api/swap-reference',headers=headers,json={'clear':True}).status_code==200
    assert not a.enabled(webapp.engine)
    assert not (e.bridge.path/'demo_v040'/'command.csv').exists()

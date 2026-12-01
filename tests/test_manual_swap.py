from datetime import datetime
from types import SimpleNamespace
import pytest
from fxii import manual_swap as m, demo_auto, demo_transport
from fxii.official_swap import JST
from fxii.execution_plan import Contract
from fxii.config import Settings

NOW=datetime(2026,11,30,17,0,tzinfo=JST).timestamp()
def body(basis='unknown'):
    return dict(date='2026-11-30',basis=basis,pairs={s:dict(buy='1' if s!='AUDUSD' else '0.01',sell='-2' if s!='AUDUSD' else '-0.31') for s in m.CURRENCIES})

def test_registration_and_expiry(system):
    store,b,_=system;q=b.snapshot()
    assert m.current(store,q,NOW) is None
    assert m.register(store,q,body(),NOW)==body()
    assert m.current(store,q,NOW)==body()
    assert m.current(store,dict(q,account=q['account']+1),NOW) is None
    assert m.current(store,q,NOW+7*3600)==body()
    assert m.current(store,q,NOW+14*3600-1)==body()
    assert m.current(store,q,NOW+14*3600) is None
    assert m.current(store,dict(q,demo=0),NOW) is None

@pytest.mark.parametrize('bad',['NaN','1e5','1.5','10001',''])
def test_invalid_amount(bad):
    x=body();x['pairs']['USDJPY']['buy']=bad
    with pytest.raises(ValueError):m.validate(x,NOW)

def test_invalid_basis_or_missing():
    with pytest.raises(ValueError):m.validate(body('confirmed'),NOW)
    x=body();x['pairs'].pop('MXNJPY')
    with pytest.raises(ValueError):m.validate(x,NOW)
    with pytest.raises(ValueError):m.validate(body(),NOW+86400)

def test_unknown_is_not_zero():
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    r=dict(tp=151.005,lots=.01,planned_loss_jpy=600,equity=150000)
    x=m.rank_plan(c,r,'BUY',.7,body(),{},7)
    assert x['swap_jpy'] is None and x['expected_jpy'] is None
    assert x['score_jpy']==x['fx_scenario_jpy']
    assert x['single_rollover_scenario_jpy']==0 and not x['execution_enabled']
    ref=body('assume_daily');ref['pairs']['USDJPY']['buy']='135'
    x=m.rank_plan(c,r,'BUY',.7,ref,{},7)
    assert x['single_rollover_scenario_jpy']==13 and x['swap_jpy']==91
    assert x['score_jpy']-x['fx_scenario_jpy']==273
    assert not x['settlement_verified']

def test_usd_rounding():
    p=dict(quote_age_seconds=1,bid=159.7,ask=159.8)
    assert m.cash(body(),'AUDUSD','BUY',.01,100000,p)==0
    assert m.cash(body(),'AUDUSD','SELL',.01,100000,p)==-7
    with pytest.raises(ValueError):m.cash(body(),'AUDUSD','SELL',.01,100000,dict(p,quote_age_seconds=121))

def test_preview_never_dispatches(system,monkeypatch):
    store,b,_=system;q=b.snapshot()
    m.register(store,q,body(),NOW)
    e=SimpleNamespace(store=store)
    pairs={s:dict(ready=True,positions=[]) for s in m.CURRENCIES}
    state=dict(account=q['account'],server=q['server'])
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Dispatch from preview'))
    def plan(*args):
        s=args[-2]
        if s!='USDJPY':raise ValueError('test exclusion')
        c=Contract(s,150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
        r=dict(tp=151.005,lots=.01,planned_loss_jpy=600,equity=150000)
        return 1,dict(side='BUY',lots=.01),c,r,.7
    monkeypatch.setattr(demo_auto,'plan_candidate',plan)
    x=m.preview(e,q,pairs,state,Settings(),'open',NOW)
    assert len(x['candidates'])==1 and len(x['excluded'])==3
    assert x['candidates'][0]['swap_jpy'] is None and not x['execution_enabled']
    assert not m.preview(e,q,pairs,state,Settings(),'weekend',NOW)['candidates']

def test_authenticated_reference_api(system,monkeypatch):
    import time
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system
    monkeypatch.setattr(webapp,'engine',MultiEngine(store,b))
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Unexpected order submission'))
    monkeypatch.setattr(demo_transport,'arm',lambda *a,**k:pytest.fail('Unexpected arming'),raising=False)
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    # No lifespan: exercise authenticated routes without starting scheduler or workers.
    assert client.get('/api/swap-reference').status_code==401
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    assert client.get('/api/swap-reference',headers=headers).json()['reference'] is None
    value=body();value['date']=m.day(time.time())
    assert client.post('/api/swap-reference',headers=headers,json=dict(value,basis='invalid')).status_code==422
    response=client.post('/api/swap-reference',headers=headers,json=value)
    assert response.status_code==200 and response.json()['reference']==value
    assert not response.json()['execution_enabled']
    p=client.get('/api/swap-reference/preview',headers=headers).json()
    assert p['reference']==value and not p['execution_enabled']
    assert not p['candidates'] and p['excluded']
    assert client.post('/api/swap-reference',headers=headers,json={'clear':True}).json()['reference'] is None
    assert not (b.path/'command.csv').exists()
    assert not (b.path/'demo_v040'/'command.csv').exists()

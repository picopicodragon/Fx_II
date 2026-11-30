from types import SimpleNamespace
from dataclasses import replace
import time,json
import pytest
from fxii import demo_auto,demo_transport
from fxii.demo_rank import estimate,ordered
from fxii.execution_plan import Contract,Limits,plan
from fxii.config import Settings
from fxii.store import Store

def test_rank_signed_carry_and_scenario():
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    r=dict(tp=151.005,lots=.01,planned_loss_jpy=600,equity=150000)
    carry=dict(verified=True,currency='JPY',buy_per_lot_day=100,sell_per_lot_day=-100)
    a=estimate(c,r,'BUY',.70,carry,7)
    b=estimate(c,r,'BUY',.70,dict(carry,buy_per_lot_day=-100),7)
    assert a['probability_proxy']==pytest.approx(.60)
    assert a['swap_jpy']==pytest.approx(7)
    assert a['score_jpy']-a['expected_jpy']==pytest.approx(14)
    assert a['score_jpy']-b['score_jpy']==pytest.approx(42)
    assert ordered([dict(a,symbol='USDJPY'),dict(b,symbol='AUDJPY')])[0]['symbol']=='USDJPY'
    with pytest.raises(ValueError):estimate(c,r,'BUY',.7,dict(carry,zero_unverified=True),7)
    with pytest.raises(ValueError):estimate(c,r,'BUY',.7,dict(carry,buy_per_lot_day=float('nan')),7)

def test_trial_risk_isolated():
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    l=Limits(150000,5000000,150000,150000,150000,risk_cap=.015,leverage_cap=3)
    args=dict(side='BUY',atr=.3,advisory=3,confidence=.65,fund_side='BUY',decision_age=1,fund_age=1,market='open',demo=True,margin_verified=True,consistent=True)
    with pytest.raises(ValueError):plan(c,l,**args)
    r=plan(c,l,**args,demo_trial=True)
    assert r['lots']==.02
    assert 0<r['planned_loss_jpy']<=2250
    assert r['leverage']<=3
    with pytest.raises(ValueError):plan(c,l,**dict(args,demo=False),demo_trial=True)
    with pytest.raises(ValueError):plan(c,l,**dict(args,confidence=.64),demo_trial=True)
    with pytest.raises(ValueError):plan(c,l,**dict(args,consistent=False),demo_trial=True)

@pytest.mark.parametrize('fail',[False,True])
def test_tick_ranks_all_before_only_submission(tmp_path,monkeypatch,fail):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    q=dict(account=123,server=demo_transport.SERVER,balance=5000000)
    monkeypatch.setattr(demo_transport,'evidence',lambda *a:dict(version=demo_transport.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    demo_auto.arm(e,q,Settings())
    checked=[];sent=[]
    def candidate(*args):
        s=args[-2];checked.append(s)
        if s=='MXNJPY':raise ValueError('Carry unknown')
        score={'USDJPY':100,'AUDJPY':300,'AUDUSD':200}[s]
        return len(checked),dict(side='BUY',lots=.01,ranking=dict(score_jpy=score,expected_jpy=score-10,swap_jpy=5))
    def submit(*args):
        sent.append(args[2]);assert checked==list(demo_transport.SYMBOLS)
        if fail:raise ValueError('Transport blocked')
    monkeypatch.setattr(demo_auto,'candidate',candidate)
    monkeypatch.setattr(demo_transport,'submit',submit)
    pairs={s:dict(ready=True,positions=[]) for s in demo_transport.SYMBOLS}
    demo_auto.tick(e,q,pairs,dict(account=123,server=demo_transport.SERVER),Settings(),'open')
    assert sent==['AUDJPY']
    rank=json.loads(e.store.get('demo_rank_v1'))
    assert [x['symbol'] for x in rank['candidates']]==['AUDJPY','AUDUSD','USDJPY']
    assert rank['excluded']==['MXNJPY: Carry unknown']
    assert demo_auto.enabled(e) is (not fail)

def test_old_executor_cannot_arm(tmp_path,monkeypatch):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    monkeypatch.setattr(demo_transport,'evidence',lambda *a:dict(version='1.010',enabled=True,trade_allowed=True,orders=0))
    with pytest.raises(ValueError):demo_auto.arm(e,dict(account=123,server=demo_transport.SERVER,balance=5000000),Settings())

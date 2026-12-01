import json,time
from types import SimpleNamespace
import pytest
from fxii import demo_auto as a,demo_transport as t,demo_settlement_capture as sc
from fxii.demo_rank import ordered
from fxii.execution_plan import Contract
from fxii.config import Settings

def setup(system,monkeypatch):
    store,b,_=system;q=b.snapshot()
    e=SimpleNamespace(store=store,bridge=b)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *x:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    return e,q

def fake_plan(*args):
    symbol=args[-2]
    c=Contract(symbol,150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    r=dict(tp=151.005,sl=149.405,lots=.01,planned_loss_jpy=600,equity=150000,dispatch_risk_cap=1500,dispatch_gross_cap=300000)
    return 1,dict(side='BUY',lots=.01,sl=r['sl'],tp=r['tp'],loss=600,equity=150000,notional=150005),c,r,.7

def test_no_implicit_fallback(system,monkeypatch):
    e,q=setup(system,monkeypatch)
    a.arm(e,q,Settings())
    monkeypatch.setattr(a,'plan_candidate',fake_plan)
    p={'USDJPY':dict(ready=True,positions=[],carry={'verified':False},swap_diagnostic={'audit_blocked':True})}
    with pytest.raises(ValueError,match='Carry unknown'):a.candidate(e,q,p,{},Settings(),'USDJPY',time.time())
    a.arm(e,q,Settings(),policy='price_only_trial')
    _,x=a.candidate(e,q,p,{},Settings(),'USDJPY',time.time())
    r=x['ranking']
    assert r['swap_jpy'] is None and r['expected_jpy'] is None and r['score_jpy']==r['fx_scenario_jpy']
    assert not r['swap_included'] and not r['settlement_verified']
    with pytest.raises(ValueError):a.arm(e,dict(q,demo=0),Settings(),policy='price_only_trial')

@pytest.mark.parametrize('failure',[False,True])
def test_trial_requires_preentry_evidence(system,monkeypatch,failure):
    e,q=setup(system,monkeypatch)
    a.arm(e,q,Settings(),policy='price_only_trial')
    monkeypatch.setattr(a,'plan_candidate',fake_plan)
    pairs={s:dict(ready=True,positions=[],carry={'verified':False},swap_diagnostic={'audit_blocked':True}) for s in t.SYMBOLS}
    calls=[]
    def capture(*args,**kwargs):
        calls.append('evidence')
        if failure:raise ValueError('Missing baseline')
    def submit(*args):
        calls.append('submit')
        assert args[4]['ranking']['swap_jpy'] is None
    monkeypatch.setattr(sc,'record',capture)
    monkeypatch.setattr(t,'submit',submit)
    a.tick(e,q,pairs,dict(account=q['account'],server=q['server']),Settings(),'open')
    assert calls==(['evidence'] if failure else ['evidence','submit'])
    assert a.enabled(e) is not failure

def test_record_and_rate_limit(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time()
    def sample(bridge):
        return dict(account=q['account'],server=q['server'],currency='JPY',balance=q['balance'],pairs={'USDJPY':dict(positions=[],history=[])},balance_adjustments=[],settlement_verified=False)
    monkeypatch.setattr(sc,'capture',sample)
    sc.record(e,q,now,phase='pre_entry',decision_id=1)
    with e.store.connect() as db:
        db.execute("INSERT INTO demo_transport(account,server,symbol,action,created,expires,status,payload,decision_id) VALUES(?,?,?,?,?,?,?,?,?)",
                   (q['account'],q['server'],'USDJPY','OPEN',now,now+15,'acknowledged',json.dumps(dict(ranking=dict(ranking_policy='price_only_trial'))),1))
    sc.tick(e,q,now+1);sc.tick(e,q,now+2)
    assert sc.status(e.store)['samples']==2
    sc.tick(e,q,now+61)
    assert sc.status(e.store)['samples']==3 and not sc.status(e.store)['settlement_verified']

def test_mixed_basis_rejected():
    x=dict(symbol='USDJPY',score_jpy=1,expected_jpy=None,swap_jpy=None)
    assert ordered([x,dict(x,symbol='AUDJPY')])[0]['symbol']=='AUDJPY'
    with pytest.raises(ValueError):ordered([x,dict(x,expected_jpy=1,swap_jpy=0)])

def test_baseline_balance_and_private_summary(system,monkeypatch):
    e,q=setup(system,monkeypatch);now=time.time()
    sample=dict(account=q['account'],server=q['server'],currency='JPY',balance=q['balance']+1,
        pairs={'USDJPY':dict(positions=[],history=[])},balance_adjustments=[],settlement_verified=False)
    monkeypatch.setattr(sc,'capture',lambda bridge:sample)
    with pytest.raises(ValueError,match='Balance changed'):sc.record(e,q,now,phase='pre_entry',decision_id=1)
    assert sc.status(e.store,q)['samples']==0
    sample['balance']=q['balance']
    sc.record(e,q,now,phase='pre_entry',decision_id=1)
    sample['balance_adjustments']=[[str(q['account']),'987654321','123','13','6','private comment']]
    sc.record(e,q,now+1,phase='followup',decision_id=1,order_id=7)
    result=sc.status(e.store,q)
    assert result['samples']==2 and result['new_adjustment_count']==1
    assert not result['settlement_verified'] and not result['history_discontinuity']
    assert '987654321' not in json.dumps(result) and 'private comment' not in json.dumps(result)
    assert sc.status(e.store,dict(q,account=q['account']+1))['samples']==0

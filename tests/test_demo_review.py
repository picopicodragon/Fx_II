import json,time,copy
from types import SimpleNamespace
import pytest
from fxii import demo_review as r,demo_transport as t

def setup(system,monkeypatch):
    store,b,_=system;q=b.snapshot();now=time.time()
    e=SimpleNamespace(store=store,bridge=b)
    sample=dict(account=q['account'],server=q['server'],currency='JPY',balance=q['balance'],pairs={'USDJPY':dict(positions=[],history=[])},balance_adjustments=[])
    old=copy.deepcopy(sample);old['balance']+=213
    sample['pairs']['USDJPY']['history']=[['77','BUY','0.01','159.968','159.755','-213','0','0','1','2','260112','USDJPY']]
    monkeypatch.setattr(r,'capture',lambda *a:sample)
    monkeypatch.setattr(t,'evidence',lambda *a:dict(orders=0,version=t.EXECUTOR_VERSION))
    with store.connect() as db:
        db.execute("INSERT INTO demo_transport(id,account,server,symbol,action,decision_id,created,expires,status,payload,ticket) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(2,q['account'],q['server'],'USDJPY','OPEN',1,now-60,now-45,'acknowledged',json.dumps(dict(side='BUY',lots=.01)),77))
        db.execute("INSERT INTO demo_settlement_evidence(account,server,at,phase,decision_id,data) VALUES(?,?,?,?,?,?)",(q['account'],q['server'],now-61,'pre_entry',1,json.dumps(old)))
    return e,q,sample

def test_review_preserves_ack_and_requires_explicit_confirmation(system,monkeypatch):
    e,q,s=setup(system,monkeypatch)
    assert r.review(e,q,2,77)['net_jpy']=='-213'
    with e.store.connect() as db:assert r.blocked(db)
    assert r.review(e,q,2,77,True)['reviewed']
    with e.store.connect() as db:
        assert not r.blocked(db)
        assert db.execute('SELECT status FROM demo_transport').fetchone()[0]=='acknowledged'
    assert e.store.get('demo_mode_v1','off')=='off'

def test_bad_balance_or_missing_history_blocks(system,monkeypatch):
    e,q,s=setup(system,monkeypatch);s['balance']+=1
    with pytest.raises(ValueError):r.review(e,q,2,77,True)
    s['balance']-=1;s['pairs']['USDJPY']['history']=[]
    with pytest.raises(ValueError):r.review(e,q,2,77,True)
    with e.store.connect() as db:assert r.blocked(db)

def test_cumulative_losses_not_reset_on_rearm(system,monkeypatch):
    from fxii.config import Settings
    e,q,s=setup(system,monkeypatch);now=time.time()
    r.review(e,q,2,77,True)
    assert r.loss_budget(e.store,q,Settings(),now)==pytest.approx(4500-213)
    with e.store.connect() as db:
        db.execute('INSERT INTO demo_order_reviews VALUES(?,?,?,?,?,?)',(3,q['account'],q['server'],78,now,json.dumps(dict(result=dict(net_jpy='-4500',adjustments_jpy='0')))))
    with pytest.raises(ValueError,match='cumulative loss'):r.loss_budget(e.store,q,Settings(),now)
    assert r.loss_budget(e.store,q,Settings(),now+86401)==pytest.approx(4500)

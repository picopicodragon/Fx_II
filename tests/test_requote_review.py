import copy,json,time,sqlite3
from types import SimpleNamespace
import pytest
from fxii import demo_transport as t,requote_review as r

def setup(system,monkeypatch,code='UNCERTAIN_138',status='sent',ticket=0):
    store,b,_=system;q=b.snapshot();now=time.time()
    e=SimpleNamespace(store=store,bridge=b)
    root=b.path/'demo_v040';root.mkdir(exist_ok=True)
    created=now-300;expires=created+15
    (root/'ack.csv').write_text(f"3|{q['account']}|{q['server']}|OPEN|{code}|{ticket}|{int(created+1)}\n")
    with store.connect() as db:
        db.execute("INSERT INTO demo_transport(id,account,server,symbol,action,decision_id,created,expires,status,payload,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(3,q['account'],q['server'],'AUDUSD','OPEN',9,created,expires,status,'{}',code if status=='unknown' else ''))
    store.set('demo_mode_v1','auto' if status=='sent' else 'off')
    return e,q,created,expires

@pytest.mark.parametrize('code,ticket,status,expected,mode',[('UNCERTAIN_138',0,'sent','rejected','auto'),('UNCERTAIN_128',0,'sent','unknown','off'),('UNCERTAIN_138',1,'sent','unknown','off'),('UNCERTAIN_138',0,'unknown','unknown','off')])
def test_ack_classification(system,monkeypatch,code,ticket,status,expected,mode):
    e,q,_,_=setup(system,monkeypatch,code,status,ticket)
    t.poll(e)
    with e.store.connect() as db:
        assert db.execute('SELECT status FROM demo_transport').fetchone()[0]==expected
    assert e.store.get('demo_mode_v1')==mode
    assert not (e.bridge.path/'demo_v040'/'command.csv').exists()

def review_setup(system,monkeypatch):
    e,q,created,expires=setup(system,monkeypatch,status='unknown')
    sample=dict(account=q['account'],server=q['server'],currency='JPY',balance=q['balance'],pairs={s:dict(positions=[],history=[]) for s in t.SYMBOLS},balance_adjustments=[])
    monkeypatch.setattr(r,'capture',lambda *a:sample)
    monkeypatch.setattr(r,'evidence',lambda *a:dict(orders=0,version=t.EXECUTOR_VERSION))
    with e.store.connect() as db:
        for at,phase,oid in [(created-.1,'pre_entry',None),(expires+10,'followup',3),(expires+130,'followup',3)]:
            db.execute('INSERT INTO demo_settlement_evidence(account,server,at,phase,decision_id,order_id,data) VALUES(?,?,?,?,?,?,?)',(q['account'],q['server'],at,phase,9,oid,json.dumps(sample)))
    return e,q,sample

def test_review_requires_confirmation_and_preserves_original(system,monkeypatch):
    e,q,s=review_setup(system,monkeypatch)
    path=e.store.path
    assert not r.run(path,e.bridge,3)['reviewed']
    with e.store.connect() as db:assert db.execute('SELECT status FROM demo_transport').fetchone()[0]=='unknown'
    assert r.run(path,e.bridge,3,True)['reviewed']
    with e.store.connect() as db:
        assert db.execute('SELECT status FROM demo_transport').fetchone()[0]=='reconciled'
        original=json.loads(db.execute('SELECT evidence FROM demo_requote_reviews').fetchone()[0])
        assert original['original_order']['detail']=='UNCERTAIN_138'
    assert e.store.get('demo_mode_v1')=='off'

@pytest.mark.parametrize('change',['balance','history','position','ack','samples','arm'])
def test_review_refuses_conflicting_evidence(system,monkeypatch,change):
    e,q,s=review_setup(system,monkeypatch)
    root=e.bridge.path/'demo_v040'
    if change=='balance':s['balance']+=1
    elif change=='history':s['pairs']['AUDUSD']['history']=[['7','SELL','.02','.66','.66','0','0','0','1','2','260112','AUDUSD']]
    elif change=='position':s['pairs']['AUDUSD']['positions']=[{}]
    elif change=='ack':(root/'ack.csv').write_text('bad')
    elif change=='samples':
        with e.store.connect() as db:db.execute("DELETE FROM demo_settlement_evidence WHERE phase='followup'")
    elif change=='arm':(root/'arm.txt').write_text('active')
    with pytest.raises(ValueError):r.run(e.store.path,e.bridge,3,True)
    with e.store.connect() as db:assert db.execute('SELECT status FROM demo_transport').fetchone()[0]=='unknown'

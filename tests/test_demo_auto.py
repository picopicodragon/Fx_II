from types import SimpleNamespace
import time
import pytest
from fxii.store import Store
from fxii.config import Settings
from fxii import demo_auto,demo_transport

def test_opt_in_required(tmp_path,monkeypatch):
    monkeypatch.delenv('FXII_DEMO_EXECUTION',raising=False)
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    with pytest.raises(ValueError):demo_auto.arm(e,None,Settings())
    demo_auto.tick(e,None,{}, {},Settings(),'open')
    assert not (tmp_path/'demo_v040'/'command.csv').exists()

def test_arm_and_first_ack_stop(tmp_path,monkeypatch):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    q=dict(account=123,server=demo_transport.SERVER,balance=5000000)
    monkeypatch.setattr(demo_transport,'evidence',lambda *a:dict(version=demo_transport.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    demo_auto.arm(e,q,Settings())
    assert demo_auto.enabled(e)
    with e.store.connect() as db:
        db.execute("INSERT INTO demo_transport(account,server,symbol,action,created,expires,status,payload) VALUES(?,?,?,?,?,?,?,?)",(123,demo_transport.SERVER,'USDJPY','OPEN',time.time(),time.time()+15,'acknowledged','{}'))
    demo_auto.tick(e,q,{}, {},Settings(),'open')
    assert not demo_auto.enabled(e)
    with pytest.raises(ValueError):demo_auto.arm(e,q,Settings())


@pytest.mark.parametrize("minutes,elapsed,blocked",[(30,29,True),(30,30,False),(60,59,True),(60,60,False),(180,179,True),(360,180,True),(360,360,False)])
def test_demo_attempt_cooldown_configured(tmp_path,monkeypatch,minutes,elapsed,blocked):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    q=dict(account=123,server=demo_transport.SERVER,balance=5000000)
    monkeypatch.setattr(demo_transport,'evidence',lambda *a:dict(version=demo_transport.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    settings=Settings(min_minutes_between_trades=minutes)
    demo_auto.arm(e,q,settings)
    now=time.time()
    with e.store.connect() as db:
        db.execute("INSERT INTO demo_transport(account,server,symbol,action,created,expires,status,payload) VALUES(?,?,?,?,?,?,?,?)",(123,demo_transport.SERVER,'USDJPY','OPEN',now-elapsed*60,now-elapsed*60+15,'rejected','{}'))
    monkeypatch.setattr(demo_auto.time,'time',lambda:now)
    pairs={s:dict(ready=True,positions=[]) for s in demo_transport.SYMBOLS}
    calls=[]
    def no_candidate(*args):
        calls.append(args)
        raise ValueError('test: no order')
    monkeypatch.setattr(demo_auto,'candidate',no_candidate)
    demo_auto.tick(e,q,pairs,dict(account=q['account'],server=q['server']),settings,'open')
    assert (not calls)==blocked
    if blocked:assert 'Order attempt cooldown' in e.store.get('demo_block_v2')
    else:assert len(calls)==len(demo_transport.SYMBOLS)
    assert not (tmp_path/'demo_v040'/'command.csv').exists()

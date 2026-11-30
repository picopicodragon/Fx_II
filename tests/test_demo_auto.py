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

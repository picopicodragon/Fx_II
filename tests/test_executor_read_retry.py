import time,json
from types import SimpleNamespace
import pytest
from fxii import demo_transport as t,demo_auto as a
from fxii.config import Settings
from fxii.notification_policy import activate,enqueue_mail,POSITION,tick_mail
from test_notification_policy import configured

def setup(system,monkeypatch):
    store,b,_=system
    q=b.snapshot();e=SimpleNamespace(store=store,bridge=b)
    root=b.path/'demo_v040';root.mkdir(exist_ok=True)
    p=root/'executor.csv'
    p.write_text(f"{q['account']}|{q['server']}|{int(time.time())}|1|1|0|{t.EXECUTOR_VERSION}|JPY\n")
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    return e,q,p

def test_read_sharing_conflict_recovers(system,monkeypatch):
    e,q,p=setup(system,monkeypatch)
    original=t.rows;calls=[];delays=[]
    def read(path):
        calls.append(path)
        if len(calls)<=2:raise PermissionError(13,'sharing conflict')
        return original(path)
    monkeypatch.setattr(t,'rows',read)
    monkeypatch.setattr(t.time,'sleep',delays.append)
    assert t.evidence(e,q)['connected']
    assert len(calls)==3 and delays==[.05,.10]

def test_persistent_error_disarms_and_warns(system,monkeypatch):
    e,q,p=setup(system,monkeypatch)
    a.arm(e,q,Settings())
    calls=[]
    def read(path):
        calls.append(path);raise PermissionError(13,'sharing conflict')
    monkeypatch.setattr(t,'rows',read)
    monkeypatch.setattr(t.time,'sleep',lambda x:None)
    a.tick(e,q,{}, {},Settings(),'open')
    assert len(calls)==5 and not a.enabled(e)
    assert not (p.parent/'command.csv').exists()
    with e.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM events WHERE kind='demo_execution_halt' AND level='WARN'").fetchone()[0]==1

def test_stale_or_wrong_identity_not_accepted(system,monkeypatch):
    e,q,p=setup(system,monkeypatch)
    p.write_text(f"999999|{q['server']}|{int(time.time())}|1|1|0|{t.EXECUTOR_VERSION}|JPY\n")
    with pytest.raises(ValueError,match='mismatch'):t.evidence(e,q)
    p.write_text(f"{q['account']}|{q['server']}|{int(time.time()-60)}|1|1|0|{t.EXECUTOR_VERSION}|JPY\n")
    with pytest.raises(ValueError,match='mismatch'):t.evidence(e,q)

def test_unconfigured_urgent_is_audited_not_replayed(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;activate(store)
    monkeypatch.delenv('GMAIL_APP_PASSWORD')
    now=time.time()
    with store.connect() as db:
        assert not enqueue_mail(db,POSITION,'pos','Position changed',now=now,force=True)
        assert not enqueue_mail(db,'稼働・分析','normal','normal',now=now)
        assert tuple(db.execute('SELECT status,recipient FROM primary_mail_outbox').fetchone())==('unconfigured','unconfigured')
    configured(monkeypatch)
    assert tick_mail(store,now+1,lambda *a:pytest.fail('Unbound event sent')) is None

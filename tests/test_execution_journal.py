import pytest
from fxii.store import Store
from fxii.execution_journal import prepare,finish_rehearsal,report

@pytest.fixture
def db(tmp_path):
    return Store(tmp_path/"test.sqlite3")

def payload():
    return dict(symbol="USDJPY",side="BUY",lots=.01,sl=159.,tp=160.,planned_loss_jpy=300,margin_jpy=6400,notional_jpy=159300,leverage=1.062,execution_enabled=False)

def add(db, decision=1, **kw):
    return prepare(db,123,"Demo",decision,payload(),demo=True,**kw)

def test_idempotent_restart(db):
    i=add(db)
    assert add(Store(db.path))==i
    assert finish_rehearsal(db,i,accepted=True)
    assert not finish_rehearsal(db,i,accepted=True)
    assert add(db)==i
    assert report(db)["intents"][0]["status"]=="simulated_accepted"
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM execution_audit").fetchone()[0]==2
        assert conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]==0

def test_one_pending(db):
    add(db)
    with pytest.raises(ValueError):add(db,2)

def test_expired(db,monkeypatch):
    import fxii.execution_journal as j
    t=j.time.time()
    monkeypatch.setattr(j.time,"time",lambda:t)
    i=add(db,ttl=1)
    monkeypatch.setattr(j.time,"time",lambda:t+2)
    assert not finish_rehearsal(db,i,accepted=True)
    assert report(db)["intents"][0]["status"]=="expired"
    assert add(db,2)!=i

def test_live_rejected(db):
    with pytest.raises(ValueError):prepare(db,123,"Live",1,payload(),demo=False)

def test_conflicting_payload(db):
    add(db)
    p=payload();p["lots"]=.02
    with pytest.raises(ValueError):prepare(db,123,"Demo",1,p,demo=True)

def test_untrusted_flags(db):
    p=payload();p["execution_enabled"]=True
    with pytest.raises(ValueError):prepare(db,123,"Demo",1,p,demo=True)
    with pytest.raises(ValueError):prepare(db,123,"Demo",1,payload(),demo="false")

from dataclasses import replace
import pytest
from fxii.store import Store
from fxii.execution_plan import Contract,Limits,plan
from fxii.execution_journal import prepare
from fxii.paper_broker import fill,mark,report

def fixture(tmp_path,side="BUY"):
    db=Store(tmp_path/"db.sqlite3")
    c=Contract("USDJPY",159.30,159.305,100000,.001,100,.01,20,.01,1,1,1,640000,0)
    p=plan(c,Limits(150000,5000000,150000,150000,150000),side,.1,3,.8,side,1,1,"open",demo=True,margin_verified=True,consistent=True)
    i=prepare(db,123,"Demo",1,p,demo=True)
    return db,c,i

@pytest.mark.parametrize("side",["BUY","SELL"])
def test_lifecycle(tmp_path,side):
    db,c,i=fixture(tmp_path,side)
    assert fill(db,i,c,account=123,server="Demo",demo=True)
    assert not fill(db,i,c,account=123,server="Demo",demo=True)
    assert not mark(db,c,account=123,server="Demo",demo=True)
    q=replace(c,bid=158.9,ask=158.905) if side=="BUY" else replace(c,bid=159.7,ask=159.705)
    r=mark(Store(db.path),q,account=123,server="Demo",demo=True)
    assert r[0]["reason"]=="SL" and r[0]["pnl_jpy"]<0
    assert not mark(db,q,account=123,server="Demo",demo=True)
    assert report(db,123,"Demo")["closed_count"]==1
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM commands").fetchone()[0]==0

def test_reject_identity(tmp_path):
    db,c,i=fixture(tmp_path)
    with pytest.raises(ValueError):fill(db,i,c,account=124,server="Demo",demo=True)
    with pytest.raises(ValueError):fill(db,i,c,account=123,server="Demo",demo=False)

def test_risk_changed(tmp_path):
    db,c,i=fixture(tmp_path)
    assert not fill(db,i,replace(c,bid=159.31,ask=159.315),account=123,server="Demo",demo=True)

def test_take(tmp_path):
    db,c,i=fixture(tmp_path)
    assert fill(db,i,c,account=123,server="Demo",demo=True)
    r=mark(db,replace(c,bid=160,ask=160.005),account=123,server="Demo",demo=True)
    assert r[0]["reason"]=="TP" and r[0]["pnl_jpy"]>0

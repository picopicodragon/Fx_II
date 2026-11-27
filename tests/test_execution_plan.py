from dataclasses import replace
import pytest
from fxii.execution_plan import Contract,Limits,plan

def contract(symbol="USDJPY"):
    return Contract(symbol,159.30,159.305,100000,.001,100,.01,20,.01,1,1,1,640000,0)

def limits():
    return Limits(150000,5000000,150000,150000,150000)

def run(c=None,l=None,**kw):
    args=dict(side="BUY",atr=.1,advisory=3,confidence=.8,fund_side="BUY",decision_age=1,fund_age=1,market="open",demo=True,margin_verified=True,consistent=True)
    args.update(kw)
    return plan(c or contract(),l or limits(),**args)

def test_usdjpy_virtual():
    r=run()
    assert r["lots"]==.02
    assert r["execution_enabled"] is False
    assert r["planned_loss_jpy"]<=1500

def test_audusd_conversion():
    c=Contract("AUDUSD",.65,.65005,100000,.00001,159,.01,20,.01,159,1,1,420000,0)
    r=run(c,atr=.001,advisory=2)
    assert r["lots"]>=.01 and r["planned_loss_jpy"]<=1500

@pytest.mark.parametrize("patch",[dict(demo=False),dict(margin_verified=False),dict(consistent=False),dict(market="weekend"),dict(confidence=.7),dict(fund_side="SELL"),dict(decision_age=7201),dict(advisory=0)])
def test_reject(patch):
    with pytest.raises(ValueError):run(**patch)

def test_loss_limit():
    with pytest.raises(ValueError):run(l=replace(limits(),daily_start=160000))

def test_minimum():
    with pytest.raises(ValueError):run(l=replace(limits(),equity=10000))

def test_conversion_stale():
    with pytest.raises(ValueError):run(c=replace(contract(),conversion_age=121))

import pytest
from fxii.shadow_risk import preview,exposure
from fxii.config import Settings

def test_shadow_minimum(system):
    _,b,_=system
    q=b.snapshot();q['spread_pips']=.5
    with pytest.raises(ValueError,match='minimum lot'):preview(q,.5,'BUY',100000,Settings(),{'gross_jpy':0,'stop_risk_jpy':0},1000000,'open')
def test_shadow_no_order(system):
    store,b,_=system
    q=b.snapshot();q['spread_pips']=.5
    r=preview(q,.05,'BUY',500000,Settings(),{'gross_jpy':0,'stop_risk_jpy':0},1000000,'open')
    assert r['execution_enabled'] is False and r['notional_jpy']<=500000
    assert not store.commands()
def test_shadow_closed(system):
    _,b,_=system
    with pytest.raises(ValueError):preview(b.snapshot(),.05,'BUY',500000,Settings(),{'gross_jpy':0,'stop_risk_jpy':0},1000000,'weekend')

import pytest
from fxii.monitor import carry
from fxii.units import price_loss_per_lot
from fxii.risk import size_and_stops,RiskRejected
from fxii.config import Settings

def test_screen_regression(system):
    _,b,_=system
    s=dict(b.snapshot(),swap_long=.86,swap_short=-1.48)
    for raw in (.001,1):
        c=carry(dict(s,tick_size=raw))
        assert c['verified']
        assert c['buy_per_lot_day']==pytest.approx(86)
        assert c['sell_per_lot_day']==pytest.approx(-148)
        assert c['buy_per_10000_day']==pytest.approx(8.6)
        assert not c['settlement_verified']

def test_price_risk_units(system):
    _,b,_=system
    s=b.snapshot()
    assert price_loss_per_lot(s,.5)==50000
    for raw in (.001,1):
        o=size_and_stops(dict(s,tick_size=raw),.2,'BUY',Settings())
        loss=abs(s['ask']-o['sl'])*100000*o['lots']
        assert loss<=s['equity']*.01
    with pytest.raises(RiskRejected):size_and_stops(dict(s,tick_value=100000),.2,'BUY',Settings())

def test_anomaly_and_margin(system):
    _,b,_=system
    s=b.snapshot()
    for patch in ({'swap_long':860},{'tick_value':100000},{'contract_size':10000},{'tick_price_size':0},{'swap_type':2},{'swap_type':3,'margin_currency':''}):
        assert not carry(dict(s,**patch))['verified']
    c=carry(dict(s,swap_type=3,margin_currency='USD',swap_long=1,swap_short=-1))
    assert c['buy_per_lot_day']==s['bid']
    assert c['sell_per_lot_day']==-s['ask']

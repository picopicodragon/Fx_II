import pytest
from fxii.portfolio import Observer,inspect
from fxii.bridge import STATE_FIELDS
from fxii.monitor import carry

@pytest.mark.parametrize('symbol,bid', [('MXNJPY',8.5),('AUDJPY',100.0)])
def test_observer_contract(system,tmp_path,symbol,bid):
    _,_,s=system
    s.update(symbol=symbol,bid=bid,ask=bid+.005,trade_allowed=0,contract_size=100000,tick_value=100,swap_long=.5,swap_short=-.8)
    b=Observer(symbol,tmp_path)
    (tmp_path/'state.csv').write_text('|'.join(str(s[k]) for k in STATE_FIELDS)+'\n')
    q=b.snapshot()
    assert carry(q)['buy_per_lot_day']==50
    assert not inspect(b,s['account']+1,s['server'])['ready']
    assert inspect(b,s['account'],s['server'])['quote']['contract_size']==100000
    with pytest.raises(RuntimeError):b.write_command(1,'BUY',{})

def test_swap_base_currency(system):
    _,_,s=system
    s.update(symbol='AUDJPY',bid=100,ask=100.01,swap_type=3,margin_currency='AUD',swap_long=.5,swap_short=-.8)
    assert carry(s)['buy_per_lot_day']==50
    s['margin_currency']='USD'
    assert not carry(s)['verified']

def test_observer_reject_wrong_symbol(system,tmp_path):
    _,_,s=system
    (tmp_path/'state.csv').write_text('|'.join(str(s[k]) for k in STATE_FIELDS)+'\n')
    with pytest.raises(ValueError):Observer('MXNJPY',tmp_path).snapshot()

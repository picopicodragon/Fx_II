from fxii.monitor import live_state,trailing_stop,carry
def test_live_and_trailing():
    assert live_state(151,150,{'resistance':150.5,'support':149},.15)=={'rapid':'HIGH','breakout':'HIGH'}
    s=dict(bid=151,ask=151.01,stop_level=25,point=.001,digits=3)
    p=dict(side='BUY',sl=149,price=150)
    assert trailing_stop(s,p,.1,2)==150.8
    p['sl']=150.9
    assert trailing_stop(s,p,.1,2) is None
def test_margin_swap():
    assert carry(dict(swap_type=3,currency='JPY',swap_long=100,swap_short=-120,symbol='USDJPY',contract_size=100000,point=.001,tick_price_size=.001,tick_value=100,bid=150,margin_currency='JPY'))['buy_per_lot_day']==100

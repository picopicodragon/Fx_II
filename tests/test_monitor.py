from fxii.monitor import metrics,states,transitions,carry
def test_monitor(system):
    _,bridge,_=system
    m=metrics(bridge.bars('H1'))
    assert 0<=m['rsi']<=100 and 0<=m['adx']<=100
    s=states(m)
    assert transitions(s,s)==[]
    assert transitions({'rsi':'MID'},{'rsi':'HIGH'})[0]['after']=='HIGH'
def test_carry():
    assert not carry({'swap_type':1})['verified']
    assert carry(dict(swap_type=0,tick_size=.001,tick_value=100,swap_long=2,swap_short=-3,currency='JPY',symbol='USDJPY',contract_size=100000,point=.001,tick_price_size=.001,bid=150))['buy_per_lot_day']==200
def test_sample(system):
    store,bridge,_=system
    s=bridge.snapshot()
    store.record_sample(s,[])
    store.record_sample(s,[])
    assert len(store.samples(s['account']))==1

def test_carry_incomplete_and_invalid():
    valid=dict(swap_type=1,currency='JPY',symbol='USDJPY',bid=150,ask=150.01,swap_long=1,swap_short=-1,contract_size=100000,point=.001,tick_price_size=.001,tick_value=100)
    for key in valid:
        partial=dict(valid);partial.pop(key)
        assert not carry(partial)['verified'],key
    for partial in (None,{}, {'swap_type':0}, {'swap_type':3},dict(valid,bid=0),dict(valid,ask=149),dict(valid,swap_long=float('nan')),dict(valid,swap_short=float('inf')),dict(valid,currency='USD'),dict(valid,swap_type=True)):
        assert not carry(partial)['verified']
    assert not carry(dict(swap_type=0,currency='JPY',tick_size=0,tick_value=10,swap_long=2,swap_short=-3))['verified']
    assert carry(valid)['verified']

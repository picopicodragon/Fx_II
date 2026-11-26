import time
from fxii.monitor import indicator_series,metrics,carry
from fxii.engine import Engine
from fxii.config import Settings

def test_series_matches_engine(system):
    _,b,_=system
    bars=b.bars('H1')
    series=indicator_series(bars)
    assert series[:64]==[None]*64
    assert series[-1]==metrics(bars)

def test_adjustments_are_separate(system):
    store,b,s=system
    at=int(time.time())
    (b.path/'balance_adjustments.csv').write_text(f"{s['account']}|123|{at}|200|6|swap candidate\n")
    for _ in range(2):store.import_adjustments(s['account'],b.adjustments(s['account']))
    assert len(store.adjustments(s['account']))==1
    assert store.trades()[1]['net']==0

def test_range(system):
    store,b,s=system
    store.record_sample(b.snapshot(),[])
    assert len(store.sample_range(s['account'],90))==1
    assert len(store.sample_range(s['account'],0))==1
    assert store.sample_range(999,0)==[]

def test_base_swap():
    s=dict(symbol='USDJPY',currency='JPY',swap_type=1,bid=150,ask=150.01,swap_long=1,swap_short=-1,contract_size=100000,point=.001,tick_price_size=.001,tick_value=100)
    assert carry(s)['buy_per_lot_day']==150
    assert carry(s)['sell_per_lot_day']==-150.01
    assert not carry(dict(s,swap_type=2))['verified']

def test_modify_protocol(system):
    store,b,s=system
    e=Engine(store,b)
    i=e._queue('MODIFY',{'account':s['account'],'ticket':123,'sl':149.9,'tp':151})
    assert (b.path/'command.csv').read_text().split('|')[4]=='MODIFY'
    (b.path/'ack.csv').write_text(f'{i}|OK|MODIFIED|123\n')
    e.poll_ack()
    assert store.pending() is None

def test_close_protocol(system):
    store,b,s=system
    e=Engine(store,b)
    i=e._queue('CLOSE',{'account':s['account'],'ticket':123})
    assert (b.path/'command.csv').read_text().split('|')[4]=='CLOSE'
    (b.path/'ack.csv').write_text(f'{i}|OK|CLOSED|123\n')
    e.poll_ack()
    assert store.pending() is None

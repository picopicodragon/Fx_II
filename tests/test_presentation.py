from datetime import datetime
from fxii.presentation import budget_view,next_fundamental,broker_offset,swap_view,JST

def test_budget_projection():
    b=budget_view([{'day':'2026-11-01','jpy':100}],datetime(2026,11,10,0,0,tzinfo=JST))
    assert b['month_end_estimate']==333.33

def test_clock_and_schedule():
    assert broker_offset(100000+7200-3,100000)==7200
    assert broker_offset(100000+1234,100000) is None
    assert next_fundamental(21601)==43200

def test_swap_view():
    assert swap_view({'verified':False},7)=={'verified':False}
    assert swap_view({'verified':True,'buy_per_lot_day':100,'sell_per_lot_day':-150},7)['sell_period']==-1050

def test_daily_ledger(system):
    store,_,_=system
    month=datetime.now(JST).strftime('%Y-%m')
    i=store.reserve('technical',15,3000,month)
    store.settle(i,.5,100,20,'completed')
    assert store.daily_spend(month)[0]['jpy']==.5

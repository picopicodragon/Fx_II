from datetime import datetime
from zoneinfo import ZoneInfo
from fxii.budget import allocation,permitted

def test_partition_arithmetic():
    assert permitted('technical',15,3000,{'technical':1785,'fundamental':900})
    assert permitted('technical',15,3000,{'technical':1800,'fundamental':900})
    assert not permitted('technical',15,3000,{'technical':2100})
    assert not permitted('fundamental',15,3000,{'technical':2100,'fundamental':900})
    assert not permitted('fundamental',15,3000,{'technical':1950,'fundamental':1050})
    assert allocation(3000,{'technical':1950,'fundamental':1000})['shared_remaining']==50

def test_atomic_partition_and_settlement(system):
    store,_,_=system
    month=datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m')
    t=store.reserve('technical',1800,3000,month,partitioned=True)
    f=store.reserve('fundamental',900,3000,month,partitioned=True)
    r=store.reserve('fundamental',300,3000,month,partitioned=True)
    assert all(x is not None for x in (t,f,r))
    assert store.reserve('technical',15,3000,month,partitioned=True) is None
    store.settle(r,15,100,20,'completed')
    assert store.reserve('technical',15,3000,month,partitioned=True) is not None
    assert store.budget_breakdown(month,3000)['shared_remaining']==270

def test_existing_ledger_counts(system):
    store,_,_=system
    month=datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m')
    store.reserve('technical',2000,3000,month)
    assert store.reserve('fundamental',900,3000,month,partitioned=True)
    assert store.reserve('fundamental',101,3000,month,partitioned=True) is None
    assert store.budget_breakdown(month,3000)['shared_remaining']==100

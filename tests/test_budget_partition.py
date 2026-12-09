from datetime import datetime
from zoneinfo import ZoneInfo
from fxii.budget import allocation,permitted,available,LIMITS

def test_partition_arithmetic():
    assert permitted('technical',15,3000,{'technical':1485,'fundamental':750})
    assert not permitted('technical',15,3000,{'technical':1500})
    assert permitted('nextgen_review',15,3000,{'nextgen_proposal':300})
    assert not permitted('fundamental',15,3000,{'technical':2000,'fundamental':990})
    assert sum(allocation(3000,{})['caps'].values())==3000

def test_atomic_partition_and_settlement(system):
    store,_,_=system
    month=datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m')
    t=store.reserve('technical',1500,3000,month,partitioned=True)
    f=store.reserve('fundamental',750,3000,month,partitioned=True)
    r=store.reserve('nextgen_proposal',300,3000,month,partitioned=True)
    assert all(x is not None for x in (t,f,r))
    assert store.reserve('technical',15,3000,month,partitioned=True) is None
    store.settle(t,15,100,20,'completed')
    assert store.reserve('technical',15,3000,month,partitioned=True) is not None
    assert store.reserve('nextgen_review',15,3000,month,partitioned=True) is not None

def test_existing_ledger_counts(system):
    store,_,_=system
    month=datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m')
    store.reserve('technical',2000,3000,month)
    assert store.reserve('fundamental',750,3000,month,partitioned=True)
    assert store.reserve('nextgen_review',251,3000,month,partitioned=True) is None
    assert store.budget_breakdown(month,3000)['remaining']==250

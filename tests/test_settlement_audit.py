import copy
import pytest
from fxii.settlement_audit import settlement_scenario as s, summarize

@pytest.mark.parametrize('amount,units,expected',[
    ('135',1000,13),('-140',1000,-14),('91',1000,9),
    ('-99',1000,-10),('11',1000,1),('-14',1000,-2),
])
def test_jpy(amount,units,expected):
    assert s(amount,units,'JPY',basis='rollover_total')==expected

def test_two_stage_usd():
    kw=dict(basis='rollover_total',close_bid='159.7',close_ask='159.8')
    assert s('0.01',1000,'USD',**kw)==0
    assert s('-0.31',1000,'USD',**kw)==-7
    assert s('0.01',10000,'USD',**kw)==1
    assert s('-0.31',10000,'USD',**kw)==-50

def test_day_basis():
    assert s('135',10000,'JPY',basis='per_day',days=3)==405
    assert s('135',10000,'JPY',basis='per_day',days=0)==0
    with pytest.raises(ValueError): s('135',10000,'JPY',basis='per_day')
    with pytest.raises(ValueError): s('135',10000,'JPY',basis='rollover_total',days=3)
    with pytest.raises(ValueError): s('135',10000,'JPY',basis='unknown')

def test_summary_never_confirms():
    p=dict(observed_utc='test',account=123,server='demo',balance=5000,
        pairs={'USDJPY':dict(positions=[],history=[])},balance_adjustments=[])
    x=summarize(p)
    assert x['status']=='NO_FXII_POSITION' and 'account' not in x
    q=copy.deepcopy(p); q['balance']=5013; q['balance_adjustments']=[['123','1','2','13','6','Swap']]
    x=summarize(q,p)
    assert x['new_adjustment_count']==1 and x['status']=='REVIEW_REQUIRED'
    assert not x['settlement_verified']
    assert summarize(p,q)['history_discontinuity']
    q['account']=456
    with pytest.raises(ValueError): summarize(q,p)

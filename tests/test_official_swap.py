import pytest
from datetime import datetime
from fxii import official_swap as s
NOW=datetime(2026,11,30,16,17,tzinfo=s.JST).timestamp()
RAW='2026/11/30 10:38:40\n0\n1\t-140\t135\t20261130\n4\t-99\t91\t20261130\n13\t-0.31\t0.01\t20261130\n44\t-14\t11\t20261130\n'
def test_native():
    x=s.parse(RAW,NOW)
    assert x['pairs']['USDJPY']['buy']=='135'
    assert x['pairs']['AUDUSD']['sell']=='-0.31'
    assert not x['production_approved']
@pytest.mark.parametrize('bad',[RAW.replace('44\t','1\t'),RAW.replace('20261130','20261129'),RAW.replace('135','NaN'),RAW.replace('0.01','0.001'),RAW.replace('2026/11/30','2026/12/01'),RAW.replace('44\t-14\t11\t20261130\n',''),RAW.replace('\n0\n','\n1\n'),RAW.replace('135','999999')])
def test_reject(bad):
    with pytest.raises(ValueError): s.parse(bad,NOW)
def test_compare():
    x=s.parse(RAW,NOW)
    q=dict(swap_type=0,point=.001,contract_size=100000,swap_long=.86,swap_short=-1.48)
    c=s.compare(x,'USDJPY',q,None)
    assert c['status']=='MISMATCH' and c['official_buy_jpy_per_lot']==1350
    q.update(swap_long=13.5,swap_short=-14)
    assert s.compare(x,'USDJPY',q,None)['status']=='MATCH'
def test_audusd():
    x=s.parse(RAW,NOW)
    q=dict(swap_type=0,point=.00001,contract_size=100000,swap_long=.26,swap_short=-.54)
    p=dict(bid=159.731,ask=159.736,age_seconds=1,quote_age_seconds=1)
    c=s.compare(x,'AUDUSD',q,p)
    assert c['status']=='MISMATCH'
    assert c['official_buy_jpy_per_lot']==pytest.approx(15.9731)
    assert c['official_sell_jpy_per_lot']==pytest.approx(-495.1816)
    assert s.compare(x,'AUDUSD',q,None)['conversion']=='UNAVAILABLE'
def test_decorate():
    p=dict(symbol='USDJPY',ready=True,carry={'verified':True})
    s.decorate(p,None,None)
    assert p['ready'] and p['mt4_carry']['verified'] and not p['carry']['verified']
    assert p['swap_diagnostic']['audit_blocked']
    assert not p['swap_diagnostic'].get('zero_unverified')
def test_cache(system,monkeypatch):
    store,_,_=system
    monkeypatch.delenv('FXII_OFFICIAL_SWAP_POLL',raising=False)
    s.refresh(store,NOW,lambda: pytest.fail('Network while disabled'))
    assert s.cached(store,NOW) is None
    monkeypatch.setenv('FXII_OFFICIAL_SWAP_POLL','1')
    monkeypatch.delenv('FXII_OFFICIAL_SWAP_PERMISSION',raising=False)
    s.refresh(store,NOW,lambda:pytest.fail('Network without permission'))
    assert s.cached(store,NOW) is None
    with pytest.raises(PermissionError): s.fetch_raw()
    monkeypatch.setenv('FXII_OFFICIAL_SWAP_PERMISSION','1')
    s.refresh(store,NOW,lambda:RAW)
    assert s.cached(store,NOW)
    s.refresh(store,NOW+1,lambda:pytest.fail('Repeated fetch'))
    assert s.cached(store,NOW+1801) is None
    def bad(): raise OSError('test')
    s.refresh(store,NOW+901,bad)
    assert s.cached(store,NOW+901) is None

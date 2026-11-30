from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
from fxii.candle_freshness import weekend_gap
from fxii import demo_auto,demo_transport
from fxii.store import Store
from fxii.config import Settings

def test_weekend_candles_observed_20261130():
    broker_now=1796010147
    now=broker_now-7200
    assert weekend_gap(1795809600,14400,broker_now,7200,now)
    assert weekend_gap(1795737600,86400,broker_now,7200,now)
    # Once the Monday H4 closes, a missing Monday candle must not be accepted.
    assert not weekend_gap(1795809600,14400,broker_now+3600,7200,now+3600)
    assert not weekend_gap(1795809600-14400,14400,broker_now,7200,now)
    assert not weekend_gap(1795737600-86400,86400,broker_now,7200,now)
    assert not weekend_gap(1795809600,14400,broker_now,None,now)
    assert not weekend_gap(1795809600,14400,broker_now,7200,now+600)

def test_weekend_pause_keeps_consent_but_no_lease(tmp_path,monkeypatch):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    root=tmp_path/'demo_v040';root.mkdir()
    (root/'arm.txt').write_text('expired')
    e.store.set('demo_mode_v1','auto')
    demo_auto.tick(e,None,{}, {},Settings(),'weekend')
    assert demo_auto.enabled(e)
    assert not (root/'arm.txt').exists()
    demo_auto.tick(e,dict(demo=0),{}, {},Settings(),'weekend')
    assert not demo_auto.enabled(e)

def test_missing_primary_open_disarms(tmp_path,monkeypatch):
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    e=SimpleNamespace(store=Store(tmp_path/'db'),bridge=SimpleNamespace(path=tmp_path))
    e.store.set('demo_mode_v1','auto')
    demo_auto.tick(e,None,{}, {},Settings(),'open')
    assert not demo_auto.enabled(e)
    assert e.store.get('demo_block_v2')=='Primary snapshot unavailable'

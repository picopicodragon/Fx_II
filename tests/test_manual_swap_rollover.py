from datetime import datetime
from types import SimpleNamespace
import json,time
import pytest
from fxii import manual_swap as m,demo_auto as a,demo_transport as t
from fxii.official_swap import JST
from fxii.config import Settings

def ts(month,day,hour,minute=0,second=0):
    return datetime(2026,month,day,hour,minute,second,tzinfo=JST).timestamp()

def ref(now):
    return dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='1',sell='-2') for s in m.CURRENCIES})

@pytest.mark.parametrize('start,end',[
    (ts(12,1,11,45),ts(12,2,7)),
    (ts(12,2,0,30),ts(12,2,7)),
    (ts(12,2,7),ts(12,3,7)),
    (ts(7,1,12),ts(7,2,6)),
    (ts(7,2,6),ts(7,3,6)),
    (ts(3,7,12),ts(3,8,7)),
    (ts(3,8,12),ts(3,9,6)),
    (ts(10,31,12),ts(11,1,6)),
    (ts(11,1,12),ts(11,2,7)),
    (ts(12,4,12),ts(12,5,7)),
])
def test_cutoff(start,end):
    assert m.next_rollover(start)==end

@pytest.mark.parametrize('start,end',[(ts(12,1,11),ts(12,3,11)),(ts(7,1,11),ts(7,3,11)),(ts(12,2,0,30),ts(12,4,0,30)),(ts(12,4,12),ts(12,6,12)),(ts(3,7,12),ts(3,9,12)),(ts(10,31,12),ts(11,2,12))])
def test_reference_boundary(system,start,end):
    store,b,_=system;q=b.snapshot();value=ref(start)
    m.register(store,q,value,start)
    assert m.current(store,q,start-1) is None
    assert m.current(store,q,end-0.001)==value
    view=m.history_view(store,q,end-0.001)
    assert view['reference']==value and view['eligible']
    assert view['validity_hours']==48
    assert m.current(store,q,start+86400)==value
    assert view['expires_at_jst']==datetime.fromtimestamp(end,JST).isoformat()
    assert view['previous'] is None
    view=m.history_view(store,q,end)
    assert view['reference'] is None and not view['eligible']
    assert view['expires_at_jst'] is None and view['draft']==value
    assert m.current(store,q,end+1) is None
    with pytest.raises(ValueError):m.required(store,q,end)

def test_legacy_reference_no_renewal(system):
    store,b,_=system;q=b.snapshot();start=ts(12,1,12);value=ref(start)
    store.set(m.KEY,json.dumps(dict(account=q['account'],registered_at=start,value=value)))
    assert m.current(store,q,ts(12,2,1))==value
    assert m.current(store,q,ts(12,2,7))==value
    assert m.current(store,q,ts(12,3,12)) is None
    assert m.history_view(store,q,ts(12,3,12))['draft']==value
    with store.connect() as db:assert db.execute('SELECT COUNT(*) FROM manual_swap_history').fetchone()[0]==0

def test_expiry_during_maintenance(system,monkeypatch):
    store,b,_=system;q=b.snapshot();e=SimpleNamespace(store=store,bridge=b)
    start=ts(12,1,12);end=ts(12,3,12)
    m.register(store,q,ref(start),start)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *args:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    monkeypatch.setattr(time,'time',lambda:start)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(t,'submit',lambda *args:pytest.fail('Unexpected dispatch'))
    monkeypatch.setattr(time,'time',lambda:ts(12,2,7))
    a.tick(e,None,{}, {},Settings(),'maintenance')
    assert a.enabled(e)
    monkeypatch.setattr(time,'time',lambda:end-1)
    a.tick(e,None,{}, {},Settings(),'maintenance')
    assert a.enabled(e)
    monkeypatch.setattr(time,'time',lambda:end)
    a.tick(e,None,{}, {},Settings(),'maintenance')
    assert not a.enabled(e)
    assert 'expired' in store.get('demo_block_v2')

def test_lease_does_not_cross_cutoff(system,monkeypatch):
    store,b,_=system;q=b.snapshot();e=SimpleNamespace(store=store,bridge=b)
    start=ts(12,1,12);end=ts(12,3,12);value=ref(start)
    m.register(store,q,value,start)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *args:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    monkeypatch.setattr(time,'time',lambda:start)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(time,'time',lambda:end-15)
    with pytest.raises(ValueError,match='expires within order lease'):
        t.submit(e,q,'USDJPY','OPEN',dict(ranking=dict(ranking_policy='manual_swap_trial',operator_reference=value)),1)
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_dashboard_expiry_display():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]/'fxii'/'static'
    assert 'id="swapRefExpiry"' in (root/'index.html').read_text(encoding='utf-8')
    assert 'manual_swap_expires_at_jst' in (root/'app.js').read_text(encoding='utf-8')

def test_reregistration_after_expiry_requires_new_consent(system,monkeypatch):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system;q=b.snapshot()
    start=ts(12,1,12);end=ts(12,3,12)
    m.register(store,q,ref(start),start)
    e=MultiEngine(store,b)
    monkeypatch.setattr(webapp,'engine',e)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *args:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    monkeypatch.setattr(time,'time',lambda:start)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(b,'snapshot',lambda:q)
    monkeypatch.setattr(t,'submit',lambda *args:pytest.fail('Unexpected dispatch'))
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    monkeypatch.setattr(time,'time',lambda:end)
    assert not t.status(e,q)['execution_enabled']
    assert a.enabled(e) # no scheduler tick yet
    result=client.post('/api/swap-reference',headers=headers,json=ref(end))
    assert result.status_code==200 and result.json()['eligible']
    assert result.json()['expires_at_jst']=='2026-12-05T12:00:00+09:00'
    assert not a.enabled(e)
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_refresh_before_expiry_preserves_consent(system,monkeypatch):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system;q=b.snapshot()
    start=ts(12,1,12);refresh=ts(12,2,12)
    m.register(store,q,ref(start),start)
    e=MultiEngine(store,b)
    monkeypatch.setattr(webapp,'engine',e)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *args:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    monkeypatch.setattr(time,'time',lambda:start)
    a.arm(e,q,Settings(),policy='manual_swap_trial')
    monkeypatch.setattr(b,'snapshot',lambda:q)
    monkeypatch.setattr(t,'submit',lambda *args:pytest.fail('Unexpected dispatch'))
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    monkeypatch.setattr(time,'time',lambda:refresh)
    result=client.post('/api/swap-reference',headers=headers,json=ref(refresh))
    assert result.status_code==200
    assert result.json()['expires_at_jst']=='2026-12-04T12:00:00+09:00'
    assert t.status(e,q)['manual_swap_validity_hours']==48
    assert a.enabled(e)
    assert not (b.path/'demo_v040'/'command.csv').exists()

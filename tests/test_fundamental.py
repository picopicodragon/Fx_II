from datetime import datetime
from fxii import fundamental as f
from fxii.engine import Engine
from fxii.config import Settings

NOW=datetime(2026,11,26,12,0,tzinfo=f.JST).timestamp()
def article(title,at=NOW):
    return dict(title=title,at=at,url='https://example.com',source='test',summary='')

def test_even_jst_schedule():
    assert f.next_slot(NOW)==NOW+7200
    assert f.plan({},NOW)=='periodic'
    s=f.attempted({},NOW,'periodic')
    assert f.plan(s,NOW+7199) is None
    assert f.plan(s,NOW+7200)=='periodic'

def test_news_baseline_dedup_and_age():
    a=article('Fed rate decision - Reuters')
    s=f.observe({},[a],NOW)
    assert not s['pending']
    b=article('Fed rate decision - Bloomberg',NOW+10)
    s=f.observe(s,[b,article('BOJ policy rate hike',NOW+10),article('US CPI report',NOW-8000)],NOW+10)
    assert len(s['pending'])==1
    s=f.observe(s,[b],NOW+7211)
    assert not s['pending']

def test_event_cooldown_and_daily_limit():
    a=article('Japan currency intervention')
    s=f.attempted({'pending':{'x':a}},NOW,'periodic')
    assert f.plan(s,NOW+899) is None
    assert f.plan(s,NOW+900)=='event'
    s=f.attempted(s,NOW+900,'event')
    assert s['event_count']==1
    assert f.plan(dict(s,event_count=8),NOW+1800) is None
    assert f.plan(dict(s,event_count=8),NOW+7200)=='periodic'

def test_weekend():
    assert f.plan({},datetime(2026,11,28,12,tzinfo=f.JST).timestamp()) is None

def test_scheduler_integrated(system,monkeypatch):
    store,b,_=system
    e=Engine(store,b)
    import fxii.engine as mod
    monkeypatch.setattr(mod.time,'time',lambda:NOW)
    articles=[article('Fed rate decision'),article('USDJPY market update')]
    monkeypatch.setattr(mod,'fetch',lambda urls:(articles,[]))
    calls=[]
    monkeypatch.setattr(e,'run_analysis',lambda *a,**kw:(calls.append(kw) or dict(signal='HOLD',confidence=.7,risk_flags=[])))
    e._fundamental_schedule(Settings())
    e._fundamental_schedule(Settings())
    assert len(calls)==1
    assert calls[0]['place_order'] is False
    assert calls[0]['news_context'][2]=='periodic'
    assert f.load(store)['last_success']==NOW
    assert 'NEWS' in store.get('monitor_pending')
    assert not store.commands()

def test_failure_retains_pending(system,monkeypatch):
    store,b,_=system
    e=Engine(store,b)
    import fxii.engine as mod
    monkeypatch.setattr(mod.time,'time',lambda:NOW)
    a=article('BOJ policy rate hike')
    f.save(store,{'initialized':True,'last_poll':NOW,'last_feed_success':NOW,'pending':{'a':a}})
    import json
    store.set('news_cache',json.dumps([a,article('USDJPY market update')]))
    def fail(*a,**kw):raise RuntimeError('API failure')
    monkeypatch.setattr(e,'run_analysis',fail)
    e._fundamental_schedule(Settings())
    assert f.load(store)['pending']
    assert f.load(store)['last_attempt']==NOW
    assert not store.commands()

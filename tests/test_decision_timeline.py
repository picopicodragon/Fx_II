import json,time
import pytest

def add(db,kind,at,account=123456,symbol='USDJPY',mode='observation',signal='BUY',confidence=.75,raw=None):
    meta=json.dumps(dict(account=account,symbol=symbol,mode=mode)) if raw is None else raw
    db.execute('INSERT INTO decisions(at,kind,signal,confidence,explanation,metadata) VALUES(?,?,?,?,?,?)',(at,kind,signal,confidence,'reason',meta))

def test_timeline_scope_order_and_missing(system):
    store,_,_=system;now=time.time()
    with store.connect() as db:
        add(db,'technical',now-60)
        add(db,'fundamental',now-120,signal='KEEP')
        add(db,'technical',now-30,account=999)
        add(db,'technical',now-20,mode='live')
        add(db,'technical',now-10,symbol='AUDUSD')
        add(db,'technical',now-5,raw='{bad')
        add(db,'technical',now+60)
        add(db,'technical:AUDUSD',now-15,symbol='AUDUSD',signal='CLOSE')
        add(db,'technical',now-2,signal='INVALID')
        add(db,'technical',now-1,confidence=1.5)
    x=store.decision_timeline(123456,'USDJPY',now)
    assert x['account_ready'] and not x['truncated']
    assert [(r['kind'],r['signal']) for r in x['rows']]==[('fundamental','KEEP'),('technical','BUY')]
    assert store.decision_timeline(123456,'AUDUSD',now)['rows'][0]['signal']=='CLOSE'
    assert store.decision_timeline(None,'USDJPY',now)['rows']==[]
    with pytest.raises(ValueError):store.decision_timeline(123456,'BAD',now)

def test_timeline_caps_each_kind_independently(system):
    store,_,_=system;now=time.time()
    with store.connect() as db:
        for i in range(502):add(db,'technical',now-1000+i)
        add(db,'fundamental',now-10000)
    x=store.decision_timeline(123456,'USDJPY',now)
    assert x['truncated'] and len(x['rows'])==501
    assert x['rows'][0]['kind']=='fundamental'
    assert x['rows'][1]['at']==now-998

def test_authenticated_research_timeline(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,s=system;now=time.time()
    with store.connect() as db:add(db,'technical',now-10,account=s['account'])
    old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/research').status_code==401
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        d=c.get('/api/research',headers=h).json()
        assert len(d['decision_timeline']['rows'])==1
        assert d['decision_timeline']['rows'][0]['signal']=='BUY'
        page=c.get('/').text
        for key in ('priceCursorLabel','decisionchart','decisionTimelineRows','decisionRange'):assert 'id="'+key+'"' in page
    finally:webapp.engine=old

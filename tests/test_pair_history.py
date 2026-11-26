from fxii.pair_history import view
from fxii.portfolio import Observer
from fxii.bridge import STATE_FIELDS

def test_pair_samples_and_history_isolated(system):
    store,b,s=system
    t=dict(ticket=123,side='BUY',lots=.1,open_price=8,close_price=9,pnl=100,swap=2,commission=-1,net=101,open_time=100,close_time=200)
    store.record_pair(s,[],[t])
    m=dict(s,symbol='MXNJPY')
    store.record_pair(m,[dict(side='BUY',lots=.1,pnl=5,swap=2)],[])
    assert view(store,s,'USDJPY',1)['performance']['net']==101
    assert view(store,s,'MXNJPY',1)['performance']['total']==0
    assert view(store,s,'MXNJPY',1)['samples'][0]['floating']==5
    assert view(store,s,'AUDJPY',1)['performance'] is None
    assert view(store,dict(s,server='Other'),'USDJPY',1)['performance'] is None
    assert view(store,dict(s,account=999),'USDJPY',1)['samples']==[]

def test_no_history_is_unknown(system):
    store,b,s=system
    store.record_pair(s,[],None)
    assert view(store,s,'USDJPY',1)['performance'] is None
    assert view(store,s,'USDJPY',1)['samples'][0]['buy']==0

def test_research_pair_selection(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,s=system
    old=webapp.engine
    webapp.engine=MultiEngine(store,b)
    try:
        client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
        d=client.get('/api/research?symbol=MXNJPY',headers=headers).json()
        assert d['symbol']=='MXNJPY' and not d['feed_ready'] and d['positions'] is None
        assert not d['realized'] and not d['pair_samples'] and d['pair_performance'] is None
        assert client.get('/api/research?symbol=BAD',headers=headers).status_code==422
    finally:webapp.engine=old

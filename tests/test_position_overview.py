
from types import SimpleNamespace
from fxii.portfolio import position_overview

SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
def bridges():
    out={}
    for s in SYMBOLS:
        q=dict(symbol=s,account=123,server='RakutenSecurities-Demo',currency='JPY',demo=1,age_seconds=1,quote_age_seconds=2,bid=10,ask=11)
        out[s]=SimpleNamespace(q=q,ps=[],snapshot=lambda q=q:q)
        out[s].positions=lambda b=out[s]:b.ps
    return out
def position(s,t,side,lots,pnl):
    return dict(symbol=s,ticket=t,magic=260112,side=side,lots=lots,pnl=pnl,swap=1000)
def test_overview_all_pairs_and_price_pnl_only():
    b=bridges()
    b['AUDUSD'].ps=[position('AUDUSD',1,'SELL',.02,-32)]
    b['USDJPY'].ps=[position('USDJPY',2,'BUY',.01,10)]
    x=position_overview(b)
    assert x['complete_count']==4
    assert x['pairs'][1]['floating']==0 and x['pairs'][1]['status']=='observed'
    assert x['total']==dict(buy=.01,sell=.02,floating=-22)
def test_missing_stale_or_wrong_identity_not_zero():
    b=bridges();b['MXNJPY'].q['quote_age_seconds']=121;b['AUDJPY'].q['account']=456
    b['AUDUSD'].ps=[position('AUDUSD',1,'SELL',.02,-32)]
    x=position_overview(b)
    assert x['complete_count']==2 and x['pairs'][1]['buy'] is None and x['pairs'][2]['floating'] is None
    assert x['total']==dict(buy=None,sell=None,floating=None)
    b['USDJPY'].q['server']='Live'
    assert position_overview(b)['complete_count']==0
def test_duplicate_or_bad_position():
    b=bridges();b['USDJPY'].ps=[position('USDJPY',1,'BUY',.01,5)]
    b['AUDUSD'].ps=[position('AUDUSD',1,'SELL',.02,-32)]
    assert position_overview(b)['complete_count']==0
    b['AUDUSD'].ps=[position('AUDUSD',2,'SELL',.02,float('nan'))]
    assert position_overview(b)['complete_count']==3
def test_position_overview_authenticated_route(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system;old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/portfolio').status_code==401
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        x=c.get('/api/portfolio',headers=h).json()['position_overview']
        assert [r['symbol'] for r in x['pairs']]==list(SYMBOLS)
        assert x['pairs'][0]['status']=='observed' and x['pairs'][0]['floating']==0
        assert x['complete_count']==1 and x['total']['floating'] is None
    finally:webapp.engine=old

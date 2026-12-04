import json,time
from fxii.trade_history import report
from fxii.portfolio import position_overview
from test_position_overview import bridges,position

def test_history_account_scope_pagination_and_details(system):
    store,b,s=system;now=int(time.time());bs=bridges()
    key=(123,'RakutenSecurities-Demo')
    with store.connect() as db:
        for i,sym,account in ((1,'USDJPY',123),(2,'AUDUSD',123),(3,'USDJPY',999),(4,'EURJPY',123)):
            db.execute('INSERT INTO pair_trades VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(account,key[1],sym,i,'BUY',.01,150,151,100,-2,-3,95,now-100,now+i))
            db.execute('INSERT INTO demo_transport(id,account,server,symbol,action,created,expires,status,payload,detail,ticket) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i,account,key[1],sym,'OPEN',now+i,now+15,'acknowledged',json.dumps(dict(side='BUY',lots=.01,sl=149,tp=151,secret='not exported')),'OK',i))
        db.execute('INSERT INTO kv(key,value) VALUES(?,?)',('pair_history:'+json.dumps((*key,'USDJPY')),str(now)))
    x=report(store,bs,limit=1)
    assert x['account_ready'] and x['closed_count']==x['order_count']==2
    assert x['closed'][0]['ticket']==2 and x['closed'][0]['net']==95
    assert x['orders'][0]['sl']==149 and 'payload' not in x['orders'][0]
    assert 'not exported' not in str(x)
    y=report(store,bs,closed_offset=1,order_offset=1,limit=1)
    assert y['closed'][0]['ticket']==1 and y['orders'][0]['id']==1
    assert report(store,bs,'USDJPY')['closed_count']==1
    bs['USDJPY'].q['account']=456
    assert report(store,bs)['closed_count']==0
    bs['USDJPY'].q['demo']=0
    assert not report(store,bs)['account_ready']

def test_history_route_auth_and_filters(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,s=system;old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/trade-history').status_code==401
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        d=c.get('/api/trade-history',headers=h).json()
        assert d['account_ready'] and d['closed']==[] and d['orders']==[]
        assert c.get('/api/trade-history?symbol=EURJPY',headers=h).status_code==422
        assert c.get('/api/trade-history?limit=501',headers=h).status_code==422
    finally:webapp.engine=old

def test_pair_cards_quote_and_scoped_decisions():
    bs=bridges();now=time.time()
    state=dict(account=123,server='RakutenSecurities-Demo',pairs={'AUDUSD':dict(technical=dict(signal='HOLD',confidence=.7,at=now),fundamental=dict(signal='SELL',confidence=.8,at=now))})
    bs['AUDUSD'].q.update(bid=.662,ask=.6621)
    bs['AUDUSD'].ps=[position('AUDUSD',1,'SELL',.02,444)]
    x=position_overview(bs,state)
    r=x['pairs'][3]
    assert r['quote']['bid']==.662 and abs(r['quote']['spread_pips']-1)<1e-8
    assert r['technical']['confidence']==.7 and r['fundamental']['signal']=='SELL' and r['floating']==444
    state['account']=456
    assert position_overview(bs,state)['pairs'][3]['technical'] is None
    bs['AUDUSD'].q['quote_age_seconds']=121
    assert position_overview(bs,state)['pairs'][3]['quote'] is None


def test_quote_independent_of_missing_positions_but_not_changed_identity():
    bs=bridges();b=bs['AUDUSD']
    def fail():raise OSError('unavailable')
    b.positions=fail
    r=position_overview(bs)['pairs'][3]
    assert r['quote'] is not None and r['floating'] is None and r['status']=='unavailable'
    b.positions=lambda:[]
    q=dict(b.q);changed=dict(q,account=456)
    samples=iter((q,changed))
    b.snapshot=lambda:next(samples)
    r=position_overview(bs)['pairs'][3]
    assert r['quote'] is None and r['status']=='unavailable'

def test_order_decision_provenance_and_request_status(system):
    store,b,s=system;bs=bridges();now=time.time()
    with store.connect() as db:
        for i,sym in ((1,'AUDUSD'),(2,'USDJPY')):
            d=db.execute('INSERT INTO decisions(at,kind,signal,confidence,explanation,metadata) VALUES(?,?,?,?,?,?)',(now,'technical','SELL',.8,'reason '+str(i),json.dumps(dict(account=123,server='RakutenSecurities-Demo',symbol=sym,mode='observation')))).lastrowid
            db.execute('INSERT INTO demo_transport(id,account,server,symbol,action,decision_id,created,expires,status,payload,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(i,123,'RakutenSecurities-Demo','AUDUSD','OPEN',d,now+i,now+15,'rejected' if i==1 else 'unknown',json.dumps(dict(side='SELL',lots=.02)),'UNCERTAIN_138' if i==1 else 'raw private detail'))
    rows=report(store,bs)['orders']
    assert rows[0]['status']=='unknown' and rows[0]['decision'] is None and rows[0]['detail'] is None
    assert rows[1]['status']=='rejected' and rows[1]['decision']['reason']=='reason 1' and 'リクオート' in rows[1]['detail_ja']

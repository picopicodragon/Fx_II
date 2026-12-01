import json
from types import SimpleNamespace
from fxii.multi_ai import analyze_fundamentals
from fxii.config import Settings
from fxii.store import Store
from fxii.broker_evidence import audusd_carry

def test_four_batch(tmp_path):
    class Fake:
        @property
        def responses(self):return self
        def create(self,**kw):
            symbols=kw['text']['format']['schema']['required']
            assert 'AUDUSD' in symbols and len(symbols)==4
            return SimpleNamespace(status='completed',output_text=json.dumps({s:dict(signal='HOLD',confidence=.7,reason='test',risk_flags=[],market_direction='UNKNOWN',market_assessment='insufficient') for s in symbols}),usage=SimpleNamespace(input_tokens=1000,output_tokens=200))
    db=Store(tmp_path/'x.db')
    r,u,_=analyze_fundamentals(db,Settings(),{'headlines':[],'pairs':{'AUDUSD':{}}},159,Fake())
    assert len(r)==4 and u['shared']
    with db.connect() as c:assert c.execute('SELECT COUNT(*) FROM ledger').fetchone()[0]==1

def test_audusd_swap_conversion():
    q=dict(symbol='AUDUSD',account=1,server='Demo',demo=1,currency='JPY',bid=.66,ask=.66005,contract_size=100000,age_seconds=1,quote_age_seconds=1,tick_price_size=.00001,tick_value=159,point=.00001,swap_type=0,swap_long=1,swap_short=-2)
    usd=dict(symbol='USDJPY',account=1,server='Demo',demo=1,bid=159,ask=159.005,age_seconds=1,quote_age_seconds=1)
    x=audusd_carry(q,usd)
    assert x['verified'] and x['buy_per_lot_day']==159
    assert abs(x['sell_per_lot_day']+318.01)<1e-6
    assert not x['settlement_verified']

def test_audusd_research_endpoint(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.bridge import STATE_FIELDS
    from fxii.multi_engine import MultiEngine
    import pytest
    store,b,s=system
    p=b.path/'observe'/'AUDUSD';p.mkdir(parents=True)
    q=dict(s,symbol='AUDUSD',digits=5,point=.00001,bid=.66,ask=.66005,tick_value=150,tick_size=.00001,tick_price_size=.00001,trade_allowed=0)
    (p/'state.csv').write_text('|'.join(str(q[k]) for k in STATE_FIELDS)+'\n')
    (p/'positions.csv').write_text('')
    old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
        r=client.get('/api/research?symbol=AUDUSD',headers=headers)
        assert r.status_code==200
        assert r.json()['feed_ready']
        assert r.json()['pair_quote']['spread_pips']==pytest.approx(.5)
    finally:webapp.engine=old

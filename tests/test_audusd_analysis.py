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
            return SimpleNamespace(status='completed',output_text=json.dumps({s:dict(signal='HOLD',confidence=.7,reason='test',risk_flags=[]) for s in symbols}),usage=SimpleNamespace(input_tokens=1000,output_tokens=200))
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

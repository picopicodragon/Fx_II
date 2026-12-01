import json
import pytest
from types import SimpleNamespace
from fxii.multi_engine import MultiEngine
from fxii.multi_ai import analyze_fundamentals
from fxii.config import Settings
from fxii.units import SYMBOLS

class Fake:
    def __init__(self,bad=False):self.responses=self;self.bad=bad
    def create(self,**kw):
        assert set(kw['text']['format']['schema']['properties'])==set(SYMBOLS)
        assert isinstance(json.loads(kw['input']),dict)
        x={s:dict(signal='HOLD',confidence=.7,reason='test',risk_flags=[],market_direction='UNKNOWN',market_assessment='insufficient') for s in SYMBOLS}
        if self.bad:x['AUDJPY']['signal']='KEEP'
        return SimpleNamespace(status='completed',output_text=json.dumps(x),usage=SimpleNamespace(input_tokens=1000,output_tokens=200))

def test_batch_single_reservation(system):
    store,_,_=system
    r,u,p=analyze_fundamentals(store,Settings(),{'headlines':[]},150,Fake())
    assert set(r)==set(SYMBOLS)
    with store.connect() as db:assert db.execute('SELECT count(*) FROM ledger').fetchone()[0]==1
    assert u['shared']

def test_invalid_batch_rejected(system):
    store,_,_=system
    with pytest.raises(ValueError):analyze_fundamentals(store,Settings(),{'headlines':[]},150,Fake(True))
    assert not store.decisions()

def test_execution_locked(system):
    store,b,_=system
    e=MultiEngine(store,b)
    with pytest.raises(RuntimeError):e.manual('BUY',confirmation='BUY')
    with pytest.raises(RuntimeError):e._queue('BUY',{})
    with pytest.raises(ValueError):e.update_settings({'auto_trade':True})
    assert not store.commands()

def test_missing_observers_do_not_fake_readiness(system):
    store,b,_=system
    e=MultiEngine(store,b)
    s,p=e.collect()
    assert s and set(p)==set(SYMBOLS)
    assert not p['AUDJPY']['ready'] and not p['MXNJPY']['ready']

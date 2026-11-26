import json
from types import SimpleNamespace
import pytest
from fxii.ai import analyze,allowed_actions
from fxii.config import Settings
from fxii.engine import Engine

P={'ticket':123,'side':'BUY','lots':.01}

class Model:
    def __init__(self,signal,actions):
        self.responses=self
        self.signal=signal
        self.actions=actions
    def create(self,**kw):
        assert kw['text']['format']['schema']['properties']['signal']['enum']==list(self.actions)
        assert json.loads(kw['input'])['allowed_actions']==list(self.actions)
        return SimpleNamespace(status='completed',output_text=json.dumps(dict(signal=self.signal,confidence=.9,reason='test',risk_flags=[])),usage=SimpleNamespace(input_tokens=100,output_tokens=20))

@pytest.mark.parametrize('kind,positions,actions,invalid',[
    ('technical',[],('BUY','SELL','HOLD'),'KEEP'),
    ('technical',[],('BUY','SELL','HOLD'),'CLOSE'),
    ('technical',[P],('KEEP','CLOSE','HOLD'),'BUY'),
    ('technical',[P],('KEEP','CLOSE','HOLD'),'SELL'),
    ('fundamental',None,('BUY','SELL','HOLD'),'CLOSE'),
])
def test_context_schema_and_rejection(system,kind,positions,actions,invalid):
    store,_,_=system
    evidence={'positions':positions}
    assert analyze(store,Settings(),kind,evidence,150,client=Model('HOLD',actions))['signal']=='HOLD'
    with pytest.raises(ValueError,match='incompatible'):
        analyze(store,Settings(),kind,evidence,150,client=Model(invalid,actions))

def test_missing_position_snapshot():
    for p in (None,{},[{}],[P,P]):
        with pytest.raises(ValueError):allowed_actions('technical',p)

def test_replaced_position_never_closed(system,monkeypatch):
    store,b,_=system
    e=Engine(store,b)
    s=b.snapshot()
    monkeypatch.setattr(b,'positions',lambda:[dict(P,ticket=456)])
    e._maybe_order(s,Settings(auto_trade=True,auto_manage_positions=True),{},dict(signal='CLOSE',confidence=.99),expected_account=s['account'],expected_positions=[P])
    assert not store.commands()

def test_flat_keep_and_close_never_order(system):
    store,b,_=system
    e=Engine(store,b)
    s=b.snapshot()
    for signal in ('KEEP','CLOSE'):
        e._maybe_order(s,Settings(auto_trade=True,auto_manage_positions=True),{},dict(signal=signal,confidence=.99),expected_account=s['account'],expected_positions=[])
    assert not store.commands()

def test_same_position_close_and_keep(system,monkeypatch):
    store,b,_=system
    e=Engine(store,b)
    s=b.snapshot()
    monkeypatch.setattr(b,'positions',lambda:[P])
    settings=Settings(auto_trade=True,auto_manage_positions=True)
    e._maybe_order(s,settings,{},dict(signal='KEEP',confidence=.99),expected_account=s['account'],expected_positions=[P])
    assert not store.commands()
    e._maybe_order(s,settings,{},dict(signal='CLOSE',confidence=.99),expected_account=s['account'],expected_positions=[P])
    assert store.pending()['kind']=='CLOSE'
    assert json.loads(store.pending()['payload'])['ticket']==123

def test_engine_rejects_invalid_response_before_history(system):
    store,b,_=system
    e=Engine(store,b)
    with pytest.raises(ValueError,match='incompatible'):
        e.run_analysis('technical',place_order=True,client=Model('KEEP',('BUY','SELL','HOLD')))
    assert not store.decisions()
    assert not store.commands()

import json
from types import SimpleNamespace
import pytest
from fxii.ai import analyze,normalize_market_context,checked_market_context
from fxii.multi_ai import analyze_fundamentals
from fxii.config import Settings

def result(signal='BUY',direction='BUY',assessment='sufficient'):
    return dict(signal=signal,confidence=.8,reason='test',risk_flags=[],market_direction=direction,market_assessment=assessment)

@pytest.mark.parametrize('signal,direction,assessment',[
    ('BUY','BUY','insufficient'),('SELL','UNKNOWN','sufficient'),
    ('HOLD','NEUTRAL','conflicting'),('BUY','UNKNOWN','insufficient'),
    ('BUY','SELL','sufficient'),('SELL','NEUTRAL','sufficient')
])
def test_normalization_never_opens(signal,direction,assessment):
    v=dict(result(signal,direction,assessment),suggested_leverage=2)
    assert normalize_market_context(v)
    assert v['signal']=='HOLD' and v['market_direction']=='UNKNOWN'
    assert v['confidence']==v['suggested_leverage']==0
    assert v['market_assessment'] in ('insufficient','conflicting')
    assert 'MARKET_CONTEXT_CONFLICT' in v['risk_flags']
    checked_market_context(v)

@pytest.mark.parametrize('signal,direction,assessment',[
    ('BUY','BUY','sufficient'),('HOLD','NEUTRAL','sufficient'),
    ('HOLD','UNKNOWN','insufficient'),('KEEP','SELL','sufficient')
])
def test_valid_context_unchanged(signal,direction,assessment):
    v=result(signal,direction,assessment);original=dict(v)
    assert normalize_market_context(v) is None and v==original

def test_malformed_context_still_rejected():
    with pytest.raises(ValueError):normalize_market_context(result(direction='INVALID'))

class Model:
    def __init__(self,data):
        self.data=data;self.responses=self;self.calls=0
    def create(self,**kw):
        self.calls+=1
        return SimpleNamespace(status='completed',output_text=json.dumps(self.data),usage=SimpleNamespace(input_tokens=123,output_tokens=45))

def ledger(store):
    with store.connect() as db:
        return [dict(x) for x in db.execute('SELECT status,input_tokens,output_tokens FROM ledger')]

def test_technical_paid_response_recovered(system):
    store,_,_=system
    model=Model(dict(result('BUY','BUY','conflicting'),suggested_leverage=2))
    r=analyze(store,Settings(),'technical',dict(mode='observation_only',positions=[],symbol='USDJPY'),150,model)
    assert r['signal']=='HOLD' and r['market_direction']=='UNKNOWN'
    assert r['suggested_leverage']==0 and r['confidence']==0
    assert model.calls==1
    assert ledger(store)==[dict(status='completed',input_tokens=123,output_tokens=45)]

def test_batch_one_pair_conflict_does_not_discard_others(system):
    store,_,_=system
    data={s:result() for s in ('USDJPY','MXNJPY','AUDJPY','AUDUSD')}
    data['MXNJPY']=result('BUY','NEUTRAL','insufficient')
    model=Model(data)
    r,u,_=analyze_fundamentals(store,Settings(),dict(pairs={'AUDUSD':{}},headlines=[]),150,model)
    assert r['MXNJPY']['signal']=='HOLD' and r['MXNJPY']['market_direction']=='UNKNOWN'
    for s in ('USDJPY','AUDJPY','AUDUSD'):assert r[s]==data[s]
    assert model.calls==1 and u['shared']
    assert ledger(store)==[dict(status='completed',input_tokens=123,output_tokens=45)]

def test_initial_research_refresh():
    from pathlib import Path
    js=(Path(__file__).resolve().parents[1]/'fxii'/'static'/'app.js').read_text(encoding='utf-8')
    assert 'void refreshAll();void refreshStrategies();void streamLoop();' in js

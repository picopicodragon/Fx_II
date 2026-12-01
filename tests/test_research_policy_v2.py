import pytest
from fxii import strategy_research as r

def frames():
    return {'frames':{'H1':dict(atr=.03,atr_ratio=1,adx=15,ema20=150.01,ema50=150,close=150,rsi=30,bb_lower=150.01,bb_middle=150.05,bb_upper=150.1),'H4':dict(atr_ratio=1,adx=15,ema20=150.01,ema50=150),'M15':dict(change_pct=.01,macd=.02,macd_signal=.01)}}

def context(d='BUY',flag=None):
    return {k:dict(direction=d,assessment='sufficient',confidence=.8,signal='KEEP' if k=='technical' else d,leverage=0,risk_flags=[flag] if flag else []) for k in ('technical','fundamental')}

def test_trend_independent_of_held_action():
    assert r.hypothesis('A_TREND','BUY',frames(),context(),None) is None
    with pytest.raises(ValueError):r.hypothesis('A_TREND','SELL',frames(),context(),None)

def test_descriptive_flags_not_automatic_veto():
    c=context('NEUTRAL','日足弱気')
    assert r.hypothesis('C_REVERSAL','BUY',frames(),c,None)>0
    assert r.context_blockers(c)[0]==[]

@pytest.mark.parametrize('flag',['日銀介入リスク','キャリー不明','MARKET_CONTEXT_CONFLICT','OBS_TREND_DOWN + news risk','unknown'])
def test_unknown_or_material_risk_remains_blocked(flag):
    with pytest.raises(ValueError,match='unresolved risk'):r.hypothesis('C_REVERSAL','BUY',frames(),context('NEUTRAL',flag),None)

def test_strong_adverse_gate_unchanged():
    p=frames();p['frames']['H4'].update(adx=35,ema20=149)
    with pytest.raises(ValueError,match='Strong adverse'):r.hypothesis('C_REVERSAL','BUY',p,context('NEUTRAL','OBS_TREND_DOWN'),None)

def test_old_policy_comparison_blocked():
    assert r.advisory([{'mixed_policy':True}],0)['status']=='mixed_policy_history_review_required'

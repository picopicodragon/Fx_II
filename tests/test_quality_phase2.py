import pytest
from fxii import quality_phase2 as p, ai_quality as q, strategy_research as r

@pytest.mark.parametrize('flag',['OBS_TREND_UP_M5','OBS_TREND_DOWN_W1','OBS_TREND_UP_MN1','downtrend','price_downtrend','weak_short_term_momentum'])
def test_exact_observation_registry(flag):
    assert q.classify_context('BUY','sufficient',[flag])['level']==1
    ctx={k:dict(direction='BUY',assessment='sufficient',risk_flags=[flag]) for k in ('technical','fundamental')}
    assert not r.context_blockers(ctx)[0]

@pytest.mark.parametrize('flag',['intervention_risk','high_volatility','policy_uncertainty','conflicting_trend','unknown','OBS_TREND_UP_W1+news','OTHER_UNRESOLVED'])
def test_material_and_unknown_still_block(flag):
    assert q.classify_context('BUY','sufficient',[flag])['blocking']
    ctx={k:dict(direction='BUY',assessment='sufficient',risk_flags=[flag]) for k in ('technical','fundamental')}
    assert r.context_blockers(ctx)[0]

def test_horizon_contract():
    from copy import deepcopy
    from fxii.ai import SCHEMA
    s=deepcopy(SCHEMA);p.add_schema(s)
    assert set(s['properties']['horizon_forecasts']['required'])=={str(h) for h in p.HORIZONS}
    x=p.forecasts({'15':{'direction':'BUY','confidence':.7},'60':{'direction':'SELL','confidence':True}})
    assert x['15']==dict(direction='BUY',confidence=.7)
    assert x['60']==x['10080']==dict(direction='UNKNOWN',confidence=0.)

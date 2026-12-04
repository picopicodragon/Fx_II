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


def test_long_period_calendar():
    from datetime import datetime,timezone,timedelta
    from fxii.quality_features import last_complete
    def ts(y,m,d):return int(datetime(y,m,d,tzinfo=timezone.utc).timestamp())
    months=[dict(t=ts(2019+i//12,1+i%12,1)) for i in range(95)]
    assert last_complete('MN1',months,ts(2026,12,4))
    assert not last_complete('MN1',months[:-1],ts(2026,12,4))
    assert not last_complete('MN1',months+[dict(t=ts(2026,12,1))],ts(2026,12,4))
    end=datetime(2026,11,23,tzinfo=timezone.utc)
    weeks=[dict(t=int((end-timedelta(weeks=64-i)).timestamp())) for i in range(65)]
    assert last_complete('W1',weeks,ts(2026,12,4))
    assert not last_complete('W1',weeks[:-1],ts(2026,12,4))

def test_long_missing_does_not_modify_core_frames(system):
    from fxii.quality_features import enrich
    import time
    store,b,_=system;q=b.snapshot()
    extra,status=enrich(b,q,{},None,time.time())
    assert extra=={} and status=={'W1':'unavailable','MN1':'unavailable'}

def test_currency_evidence_no_fabrication():
    from fxii.quality_features import currency_evidence
    x=currency_evidence(['USDJPY','AUDUSD'],{'macro':[dict(currency='USD',surprise=None)]},{'USDJPY':dict(base_count=3,quote_count=2),'AUDUSD':dict(base_count=1,quote_count=3)})
    assert x['USD']['observed_macro_count']==1 and x['USD']['observed_surprise_count']==0
    assert x['MXN']['direct_headline_count']==0


def test_independent_horizon_evaluation():
    quotes={'USDJPY':[dict(at=100+i*60,bid=150+i*.01,ask=150.005+i*.01) for i in range(70)]}
    m=dict(symbol='USDJPY',market_direction='SELL',market_assessment='sufficient',quality_phase=p.POLICY,horizon_forecasts={'15':dict(direction='BUY',confidence=.8),'60':dict(direction='SELL',confidence=.7)})
    rows=[dict(at=100,kind='technical',signal='SELL',confidence=.8,metadata=m)]
    from fxii.quality_comparison import report
    x=report(rows,quotes,4200,[])
    assert x['phase1_count']==0 and x['phase2_count']==1
    a=next(g for g in x['paired'] if g['horizon_minutes']==15)
    assert a['baseline_hit_pct']==0 and a['phase2_hit_pct']==100
    assert not x['execution_enabled']

def test_calibration_holdout_and_integration():
    from fxii.quality_comparison import calibrated_test,integration
    assert calibrated_test([(.9,0)]*30)['candidate_pct'] is None
    x=calibrated_test([(.9,0)]*100)
    assert x['holdout_passed'] and not x['execution_enabled']
    v=dict(at=100,assessment='sufficient',risk_flags=[],horizon_forecasts={'15':dict(direction='BUY',confidence=.8)})
    latest={'USDJPY':{'technical':v,'fundamental':dict(v)}}
    rows=integration(latest,[],101)
    g=next(x for x in rows if x['strategy']=='B_LEAD' and x['horizon_minutes']==15)
    assert g['direction']=='BUY' and not g['execution_enabled']
    latest['USDJPY']['fundamental']['risk_flags']=['unknown']
    assert all(x['direction']=='UNKNOWN' for x in integration(latest,[],101))

def test_mixed_risk_policy_comparison():
    assert r.advisory([{'risk_policies':['risk_codes_v1','risk_codes_v2']}],0)['status']=='mixed_risk_policy_history_review_required'


def test_phase2_flags_preserve_material_and_unknown():
    flags=['OBS_TREND_UP_'+tf for tf in p.FRAMES]+['OBS_TREND_DOWN_'+tf for tf in p.FRAMES]+['INTERVENTION','unexpected risk']
    x=p.checked_flags(flags)
    assert 'INTERVENTION' in x and 'OTHER_UNRESOLVED' in x
    assert q.classify_context('BUY','sufficient',x)['blocking']

def test_expired_horizons_and_currency_votes():
    from fxii.quality_comparison import integration,currency_bias
    v=dict(at=100,assessment='sufficient',risk_flags=[],horizon_forecasts={'15':dict(direction='BUY',confidence=.8)})
    latest={'USDJPY':{'technical':dict(v,at=101),'fundamental':dict(v)}}
    assert all(x['direction']=='UNKNOWN' for x in integration(latest,[],1001) if x['horizon_minutes']==15)
    x=currency_bias(latest,102)
    assert next(a for a in x if a['currency']=='USD' and a['horizon_minutes']==15)['score']==80
    assert next(a for a in x if a['currency']=='JPY' and a['horizon_minutes']==15)['score']==-80
    assert next(a for a in x if a['currency']=='AUD' and a['horizon_minutes']==15)['score'] is None

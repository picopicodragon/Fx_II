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

"""Prospective research-only AI evidence contract. No execution permission."""
import math

POLICY='ai_quality_phase2_v1'
RISK_POLICY='risk_codes_v2'
HORIZONS=(15,60,240,1440,10080)
FRAMES=('M5','M15','H1','H4','D1','W1','MN1')
OBS=frozenset(('日足強い下落トレンド','日足強い上昇トレンド','日足弱気','日足強気','日足弱含み','短期反発不持続','短期反落不持続','OBS_TREND_UP','OBS_TREND_DOWN','downtrend','uptrend','price_downtrend','price_uptrend','weak_short_term_momentum')+tuple('OBS_TREND_'+d+'_'+f for d in ('UP','DOWN') for f in FRAMES))
CRITICAL=frozenset(('INTERVENTION','ABNORMAL_VOLATILITY','STALE_PRICE','重大イベント','為替介入','異常ボラティリティ','intervention_risk'))
UNRESOLVED=frozenset(('MARKET_CONTEXT_CONFLICT','INSUFFICIENT_EVIDENCE','NEWS_CONFLICT','UNCERTAIN_CARRY','重大情報不足','high_volatility','conflicting_trend','policy_uncertainty','insufficient_macro_support','OTHER_UNRESOLVED'))
CODES=sorted(OBS|CRITICAL|UNRESOLVED)
PROMPT=' Research forecasts only: return independent direction and confidence for each requested horizon in minutes, not the same direction copied mechanically. UNKNOWN for insufficient evidence; NEUTRAL only supported range. Confidence is an uncalibrated estimate of directional correctness, not trade win probability. Do not fabricate missing data. Use the exact allowed risk codes; any material risk outside the vocabulary must be OTHER_UNRESOLVED, never a descriptive observation. Different timeframe directions may coexist. Retain all material risks.'

def risk(flag):
    return 1 if flag in OBS else 3 if flag in CRITICAL else 2

def add_schema(schema):
    schema['properties']['risk_flags']['items']['enum']=CODES
    schema['properties']['horizon_forecasts']={
        'type':'object','additionalProperties':False,'required':[str(h) for h in HORIZONS],
        'properties':{str(h):{'type':'object','additionalProperties':False,
            'required':['direction','confidence'],
            'properties':{'direction':{'type':'string','enum':['BUY','SELL','NEUTRAL','UNKNOWN']},
                          'confidence':{'type':'number','minimum':0,'maximum':1}}} for h in HORIZONS}}
    schema['required'].append('horizon_forecasts')

def forecasts(value):
    # Invalid/missing forecasts cannot become actionable. Preserve baseline decision.
    out={}
    for h in HORIZONS:
        v=value.get(str(h)) if isinstance(value,dict) else None
        d=v.get('direction') if isinstance(v,dict) else None
        c=v.get('confidence') if isinstance(v,dict) else None
        valid=d in ('BUY','SELL','NEUTRAL','UNKNOWN') and type(c) in (int,float) and math.isfinite(c) and 0<=c<=1
        out[str(h)]=dict(direction=d if valid else 'UNKNOWN',confidence=float(c) if valid and d!='UNKNOWN' else 0.)
    return out

def metadata(result):
    return dict(quality_phase=POLICY,horizon_forecasts=forecasts(result.get('horizon_forecasts')),risk_policy=RISK_POLICY)


def checked_flags(value):
    # Preserve all distinct known codes. Unexpected types/codes cannot turn
    # into a harmless observation; the unresolved sentinel blocks research.
    if not isinstance(value,list):return ['OTHER_UNRESOLVED']
    out=[]
    for flag in value:
        v=flag if isinstance(flag,str) and flag in CODES else 'OTHER_UNRESOLVED'
        if v not in out:out.append(v)
    return out

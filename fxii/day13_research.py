"""Matched research-only comparisons and evidence-driven proposal scheduling."""
import math
import statistics
from collections import defaultdict

TOPICS = ('existing_strategy','discovery','market_regime','ensemble','failure_analysis',
          'missed_opportunity','exit_policy','external_feature_ablation')

def proposal_due(now,last,previous,current):
    if last and now-last<1800:return False,'cooldown'
    if previous==current:return False,'unchanged evidence'
    if not last:return True,'initial evidence'
    if current['samples']-previous.get('samples',0)>=20:return True,'20 fresh outcomes'
    for k in ('reviews','replay','regime','performance','feature_coverage'):
        if current.get(k)!=previous.get(k) and k!='performance':return True,k+' changed'
    if abs(current.get('performance',0)-previous.get('performance',0))>=5:return True,'material performance change'
    return (True,'periodic') if now-last>=14400 else (False,'waiting for new evidence')

def evidence(db,key,rows):
    import json
    from .research_v5 import regime
    samples=db.execute("SELECT COUNT(*) FROM outcomes WHERE account=? AND server=? AND status='closed'",key).fetchone()[0]
    reviews=db.execute("SELECT COUNT(*) FROM lab_reviews WHERE account=? AND server=? AND status IN ('retain','reject','insufficient')",key).fetchone()[0]
    latest=db.execute('SELECT features FROM samples WHERE account=? AND server=? ORDER BY at DESC LIMIT 4',key).fetchall()
    fs=[json.loads(r[0]) for r in latest]
    return dict(samples=samples,reviews=reviews,replay=sum(r['train']['n']>=30 for r in rows),
                regime=sorted({ '/'.join(regime(f)) for f in fs}),
                performance=round(max((r['train']['stress'] or 0 for r in rows),default=0),2),
                feature_coverage=sorted({k for f in fs for k,v in f.items() if v is not None and not k.startswith('pm_')}))

def compare(rows):
    """Same timestamps and same executable quotes; abstention earns zero.
    Fixed thresholds, never optimized on evaluated outcomes."""
    from .research_v5 import regime,stats
    groups=defaultdict(list)
    def sign(x):return (1 if x>0 else -1 if x<0 else 0) if isinstance(x,(int,float)) and math.isfinite(x) else None
    for r in rows:
        f=r['features']; base=sign(f.get('trend'))
        if base not in (-1,1):continue
        variants={
            'technical':sign(f.get('technical')), 'fundamental':sign(f.get('fundamental')),
            'timesfm':sign(f.get('timesfm_bp')), 'timesfm_h4':sign(f.get('timesfm_h4_bp')),
            'talib':sign(f.get('talib_macd_bp')), 'cot':sign(f.get('cot')),
            'local_forecast':sign(f.get('forecast_bp')),
            'tick_volume':None if f.get('tick_ratio') is None else int(f['tick_ratio']>=1.2)*base,
            'futures_volume':None if f.get('volume_ratio') is None else int(f['volume_ratio']>=1.1)*base,
            'open_interest':None if f.get('oi_expanding') is None else int(f['oi_expanding']==1)*base,
            'polymarket_direction':sign(f.get('pm_score')),
            'polymarket_risk':None if f.get('pm_risk') is None else int(f['pm_risk']<50)*base,
        }
        def pnl(d):return r['buy'] if d==1 else r['sell'] if d==-1 else 0
        for feature,v in variants.items():
            if v is None:continue
            groups[(r['symbol'],*regime(f),feature)].append((r['at'],pnl(base),pnl(base if v==base else 0)))
    result=[]
    for (symbol,trend,volatility,feature),v in sorted(groups.items()):
        v.sort();split=int(len(v)*.7); test=v[split:]
        delta=[b-a for _,a,b in test];days=len({int(t//86400) for t,_,_ in test})
        result.append(dict(symbol=symbol,trend=trend,volatility=volatility,feature=feature,n=len(v),
            baseline=stats([a for _,a,b in test]),with_feature=stats([b for _,a,b in test]),
            delta_bp=statistics.mean(delta) if delta else None,test_days=days,
            status='collecting' if len(test)<30 or days<20 else 'requires independent validation',
            execution_enabled=False,adoption_enabled=False))
    return result

def forecast_gate(vals):
    if not vals:return dict(status='collecting',adoption_enabled=False,n=0)
    errors=[abs(x-y)-abs(y) for x,y in vals]
    mean=statistics.mean(errors)
    return dict(n=len(vals),delta_mae=mean,status='collecting' if len(vals)<30 else 'underperforming' if mean>=0 else 'requires independent validation',adoption_enabled=False)

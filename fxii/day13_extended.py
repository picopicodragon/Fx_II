"""Research-only matched comparisons; no promotion or broker execution."""
import math
import statistics as st
from collections import defaultdict
from datetime import datetime, timezone

def forecast_comparison(records):
    groups=defaultdict(dict)
    for r in records:
        if r['status']!='closed' or not r['actual'] or not r['base']:continue
        groups[(r['symbol'],r['origin'],r['target'])][r['model']]=r
    rows=defaultdict(list)
    for (symbol,origin,target),models in groups.items():
        for name,r in models.items():
            actual=r['actual'];base=r['base']
            err=abs(r['predicted']-actual)/base*10000
            momentum=base*(1+r['momentum']/10000)
            ensemble=(r['predicted']+base+momentum)/3
            rows[(symbol,name,(target-origin)//3600)].append((origin,err,abs(ensemble-actual)/base*10000,abs(base-actual)/base*10000,r['lo']<=actual<=r['hi'],(r['hi']-r['lo'])/base*10000))
    result=[]
    for (symbol,model,hours),v in sorted(rows.items()):
        v.sort();v=v[int(len(v)*.7):];n=len(v)
        if not n:continue
        coverage=sum(x[4] for x in v)/n
        z=1.96;den=1+z*z/n;center=(coverage+z*z/(2*n))/den
        radius=z*math.sqrt(coverage*(1-coverage)/n+z*z/(4*n*n))/den
        result.append(dict(symbol=symbol,model=model,hours=hours,n=n,model_mae=st.mean(x[1] for x in v),ensemble_mae=st.mean(x[2] for x in v),zero_mae=st.mean(x[3] for x in v),coverage=coverage,coverage_ci=[max(0,center-radius),min(1,center+radius)],width_bp=st.mean(x[5] for x in v),status='collecting' if n<30 else 'independent validation required',adoption_enabled=False))
    # Pair return-target and price-target on identical observations.
    paired=defaultdict(list)
    for (symbol,origin,target),models in groups.items():
        for name,r in models.items():
            if not name.endswith(' / return'):continue
            baseline=models.get(name[:-9])
            if baseline and baseline['base']==r['base'] and baseline['actual']==r['actual']:
                paired[(symbol,name)].append((origin,abs(baseline['predicted']-r['actual'])/r['base']*10000,abs(r['predicted']-r['actual'])/r['base']*10000))
    for (symbol,model),v in sorted(paired.items()):
        v.sort();v=v[int(len(v)*.7):]
        if v:result.append(dict(symbol=symbol,model=model,hours=1,n=len(v),comparison='same target price vs return',price_mae=st.mean(x[1] for x in v),return_mae=st.mean(x[2] for x in v),status='collecting' if len(v)<30 else 'independent validation required',adoption_enabled=False))
    return result

def risk_comparison(rows):
    from .research_v5 import stats
    groups=defaultdict(list)
    for r in rows:
        f=r['features'];a=f.get('technical');b=f.get('fundamental');t=f.get('trend')
        if any(v not in (-1,0,1) for v in (a,b,t)):continue
        def pnl(d):return r['buy'] if d>0 else r['sell'] if d<0 else 0
        for label,d in [('agreement',a if a==b else 0),('technical_only',a),('fundamental_only',b),('trend_only',t),('majority',1 if (a,b,t).count(1)>=2 else -1 if (a,b,t).count(-1)>=2 else 0)]:
            groups[(r['symbol'],label)].append((r['at'],pnl(d)))
    return [dict(symbol=s,policy=p,holdout=stats([v for _,v in sorted(g)[int(len(g)*.7):]]),status='exploratory',execution_enabled=False) for (s,p),g in sorted(groups.items())]

def return_series(seq):
    """Percentage change in basis points, not price level."""
    return [(b['c']/a['c']-1)*10000 for a,b in zip(seq,seq[1:])]

def clock_evidence(epoch,utc,offset):
    from zoneinfo import ZoneInfo
    if offset not in (7200,10800) or abs(epoch-offset-utc)>120:return 'unverified'
    expected=10800 if datetime.fromtimestamp(utc,timezone.utc).astimezone(ZoneInfo('America/New_York')).dst() else 7200
    return 'consistent' if offset==expected else 'offset_mismatch'

def candidate_replay(src,key,now):
    """Point-in-time 12-strategy candidate archive; no reconstruction of missing AI."""
    import json
    from .research_v5 import stats
    groups=defaultdict(list);missing=defaultdict(int)
    if not src.execute("SELECT 1 FROM sqlite_master WHERE name='strategy_evaluations'").fetchone():return []
    for row in src.execute('SELECT at,data FROM strategy_evaluations WHERE account=? AND server=? AND at BETWEEN ? AND ? ORDER BY at',(*key,now-90*86400,now-3720)):
        quotes={}
        at=row['at'];payload=json.loads(row['data'])
        for c in payload.get('candidates',[])+payload.get('shadow_candidates',[]):
            s=c['symbol'];side=c['side'];strategy=c['strategy']
            def quote(target):
                k=(s,target)
                if k not in quotes:quotes[k]=src.execute('SELECT bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at BETWEEN ? AND ? ORDER BY at LIMIT 1',(*key,s,target,target+120)).fetchone()
                return quotes[k]
            a,b=quote(at+.001),quote(at+3600)
            k=(strategy,s,side)
            if not a or not b or not 0<a['bid']<=a['ask'] or not 0<b['bid']<=b['ask']:
                missing[k]+=1;continue
            mid=(a['bid']+a['ask'])/2
            net=((b['bid']-a['ask']) if side=='BUY' else (a['bid']-b['ask']))/mid*10000-1
            flow=c.get('participation') or {}
            groups[k].append((at,net,bool(c.get('eligible')),flow.get('base_eligible') is True,str(c.get('reason','eligible'))))
    result=[]
    for k in sorted(set(groups)|set(missing)):
        g=groups[k];g=g[int(len(g)*.7):]
        result.append(dict(strategy=k[0],symbol=k[1],side=k[2],missing=missing[k],n=len(g),eligible=stats([v if a else 0 for _,v,a,b,r in g]),before_participation=stats([v if b else 0 for _,v,a,b,r in g]),all_opportunities=stats([v for _,v,a,b,r in g]),blocked_reasons=dict(__import__('collections').Counter(r for _,v,a,b,r in g if not a)),scope='archived candidate replay, 1h fixed exit; not portfolio backtest',execution_enabled=False))
    return result

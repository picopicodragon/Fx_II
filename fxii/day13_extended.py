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
            if name.endswith(' / return / 4h'):baseline=models.get(name.replace(' / return / 4h',' / 4h'))
            elif name.endswith(' / return'):baseline=models.get(name[:-9])
            else:continue
            if baseline and baseline['base']==r['base'] and baseline['actual']==r['actual']:
                paired[(symbol,name,(target-origin)//3600)].append((origin,abs(baseline['predicted']-r['actual'])/r['base']*10000,abs(r['predicted']-r['actual'])/r['base']*10000))
    for (symbol,model,hours),v in sorted(paired.items()):
        v.sort();v=v[int(len(v)*.7):]
        if v:result.append(dict(symbol=symbol,model=model,hours=hours,n=len(v),comparison='same target price vs return',price_mae=st.mean(x[1] for x in v),return_mae=st.mean(x[2] for x in v),status='collecting' if len(v)<30 else 'independent validation required',adoption_enabled=False))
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

def return_series(seq,lag=1):
    """Percentage change in basis points, not price level."""
    return [(b['c']/a['c']-1)*10000 for a,b in zip(seq,seq[lag:])]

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

def optimize_weights(rows):
    """Fixed finite grid, walk-forward selection on matured outcomes only.
    Costs are already included in common_outcomes; no execution or promotion."""
    from itertools import product
    from .research_v5 import stats
    grid=[(a,b,4-a-b) for a,b in product(range(5),repeat=2) if a+b<=4]
    by=defaultdict(list)
    for r in rows:
        f=r['features'];v=tuple(f.get(k) for k in ('technical','fundamental','trend'))
        if any(x not in (-1,0,1) for x in v):continue
        by[r['symbol']].append((r['at'],v,r['buy'],r['sell']))
    result=[]
    for symbol,g in sorted(by.items()):
        g.sort();folds=[]
        def pnl(row,w):
            _,v,buy,sell=row;score=sum(x*y for x,y in zip(v,w))
            return buy if score>=2 else sell if score<=-2 else 0
        # Expanding training, disjoint 30-observation test blocks; purge 1h + quote tolerance.
        for start in range(60,len(g)-29,30):
            test=g[start:start+30];train=[r for r in g[:start] if r[0]+3720<=test[0][0]]
            if len(train)<30:continue
            def score(w):
                p=[pnl(r,w) for r in train]
                return st.mean(p)-st.pstdev(p)/math.sqrt(len(p))
            w=max(grid,key=lambda w:(score(w),-sum(abs(x-4/3) for x in w),w))
            folds.append(dict(train_n=len(train),test_start=test[0][0],test_end=test[-1][0],weights=w,selected=stats([pnl(r,w) for r in test]),equal=stats([pnl(r,(1,1,1)) for r in test])))
        result.append(dict(symbol=symbol,grid_size=len(grid),folds=folds,status='independent validation required' if folds else 'collecting',execution_enabled=False,adoption_enabled=False))
    return result

def portfolio_replay(src,key,now):
    """One open position per strategy, recorded eligible plan only.
    Fixed recorded SL/TP/deadline; no synthetic intrabar fills, no execution."""
    import json
    from .research_v5 import stats
    if not all(src.execute("SELECT 1 FROM sqlite_master WHERE name=?",(t,)).fetchone() for t in ('strategy_evaluations','ai_quality_quotes')):return []
    books=defaultdict(lambda:dict(until=0,seen=set(),values=[],missing=0,entries=0))
    for row in src.execute('SELECT at,data FROM strategy_evaluations WHERE account=? AND server=? AND at BETWEEN ? AND ? ORDER BY at',(*key,now-90*86400,now)):
        at=row['at'];p=json.loads(row['data']);groups=defaultdict(list)
        for c in p.get('candidates',[])+p.get('shadow_candidates',[]):
            if c.get('strategy'):groups[c['strategy']].append(c)
        for strategy,cs in groups.items():
            book=books[strategy]
            if at<book['until']:continue
            eligible=[c for c in cs if c.get('eligible') and isinstance(c.get('score_jpy'),(int,float)) and math.isfinite(c['score_jpy']) and (c.get('symbol'),c.get('side'),c.get('bar')) not in book['seen']]
            if not eligible:continue
            c=max(eligible,key=lambda c:(c['score_jpy'],c['symbol'],c['side']))
            s,side=c['symbol'],c['side'];plan=c.get('plan') or {}
            hours=c.get('hours')
            deadline=c.get('exit_target') or (at+hours*3600 if isinstance(hours,(int,float)) and 0<hours<=168 else None)
            pred=c.get('prediction')
            if pred and isinstance(pred.get('close_utc'),(int,float)):deadline=pred['close_utc']+3600
            if not isinstance(deadline,(int,float)) or not at<deadline<=at+168*3600 or side not in ('BUY','SELL'):book['missing']+=1;continue
            book['seen'].add((s,side,c.get('bar')));book['entries']+=1;book['until']=deadline+120
            if deadline+120>now:book['missing']+=1;continue
            qs=src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at>? AND at<=? ORDER BY at',(*key,s,at,deadline+120)).fetchall()
            if not qs or qs[0]['at']>at+120:book['missing']+=1;continue
            entry=qs[0]['ask'] if side=='BUY' else qs[0]['bid'];sign=1 if side=='BUY' else -1
            sl,tp=plan.get('sl'),plan.get('tp')
            if not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in (entry,sl,tp)) or sign*(entry-sl)<=0 or sign*(tp-entry)<=0:book['missing']+=1;continue
            last=qs[0]['at'];exit_price=None
            for q in qs:
                if q['at']-last>180 or not 0<q['bid']<=q['ask']:break
                last=q['at'];price=q['bid'] if sign>0 else q['ask']
                if sign*(price-sl)<=0 or sign*(price-tp)>=0 or last>=deadline:
                    exit_price=price;break
            if exit_price is None:book['missing']+=1;continue
            book['until']=last;book['values'].append(sign*(exit_price-entry)/entry*10000-1)
    return [dict(strategy=k,entries=b['entries'],missing=b['missing'],price_only=stats(b['values']),scope='recorded candidate single-position fixed SL/TP/deadline replay; no swap, cash sizing or trailing; gaps censored',execution_enabled=False) for k,b in sorted(books.items())]

"""Research-only analytics on independent market data; never writes execution state."""
import json
import math
import statistics as st
from collections import defaultdict
from .research_lab import dsr
from .research_v5 import stats,regime,directions

def common_outcomes(db,now):
    """First observed quote within 120 seconds, never reconstruct from candles."""
    result=[]
    for r in db.execute('SELECT * FROM observations WHERE at<=? ORDER BY at',(now-3720,)):
        def quote(t):
            return db.execute('SELECT bid,ask FROM quote_archive WHERE source=? AND symbol=? AND at BETWEEN ? AND ? ORDER BY at LIMIT 1',(r['source'],r['symbol'],t,t+120)).fetchone()
        a,b=quote(r['at']+.001),quote(r['at']+3600)
        if not a or not b:continue
        mid=(a['bid']+a['ask'])/2
        if mid<=0:continue
        result.append(dict(symbol=r['symbol'],at=r['at'],features=json.loads(r['features']),buy=(b['bid']-a['ask'])/mid*10000-1,sell=(a['bid']-b['ask'])/mid*10000-1))
    return result

def evaluate(rows):
    """Chronological calibration, no use of current/future return for decision."""
    groups=defaultdict(list);history=defaultdict(lambda:[[],[]])
    for r in rows:
        f=r['features'];symbol=r['symbol'];d=directions(f)
        if not d:continue
        a,b=f['technical'],f['fundamental']
        def net(v):return r['buy'] if v==1 else r['sell'] if v==-1 else 0
        h=history[symbol]
        eligible=[[v for t,v in x if t+3720<=r["at"]] for x in h]
        # previous samples only, with conservative shrinkage to zero
        if min(map(len,eligible))>=30:
            w=[sum(x)/(len(x)+30) for x in eligible]
            d['calibrated']=a if w[0]>max(w[1],0) else b if w[1]>max(w[0],0) else 0
        else:d['calibrated']=None
        if a!=b and all(v is not None for v in d.values()):
            for k,v in d.items():groups[(symbol,*regime(f),k)].append((r['at'],net(v)))
        h[0].append((r["at"],net(a)));h[1].append((r["at"],net(b)))
    out=[]
    for k,values in sorted(groups.items()):
        daily=defaultdict(list)
        for t,v in values:daily[int(t//86400)].append(v)
        days=[st.mean(v) for _,v in sorted(daily.items())]
        # Fixed chronological blocks, no fitted thresholds; conservative multiple search count.
        blocks=[days[i:i+14] for i in range(0,len(days),14)]
        out.append(dict(symbol=k[0],trend=k[1],volatility=k[2],method=k[3],**stats([v for _,v in values]),days=len(days),dsr=dsr(days,2880,1/math.sqrt(max(1,len(days)-1))),walk_forward=[stats(b) for b in blocks[1:] if len(b)==14]))
    return out

def quality(db,now):
    rows=[]
    for r in db.execute('SELECT * FROM feed_status ORDER BY symbol,frame'):
        x=dict(r);x['age_seconds']=max(0,now-r['at']);x['healthy']=r['status']=='received' and x['age_seconds']<=900;rows.append(x)
    return rows

def report(db,now):
    rows=common_outcomes(db,now)
    from .day13_research import compare
    from .day13_extended import risk_comparison, optimize_weights
    return dict(execution_enabled=False,matched_observations=len(rows),ablation=compare(rows),risk_comparison=risk_comparison(rows),weight_optimization=optimize_weights(rows),comparisons=evaluate(rows),quality=quality(db,now),scope='independent archive; sampled quotes; exploratory; no promotion')

def exit_variants(path,entry,side,sl,tp):
    """Common sampled path; fixed SL/TP, break-even and trailing use only prior/current prices."""
    sign=1 if side=='BUY' else -1
    risk=sign*(entry-sl)
    if risk<=0 or sign*(tp-entry)<=0 or not path:return {}
    stop=sign*(sl-entry)/entry*10000;target=sign*(tp-entry)/entry*10000
    risk_bp=-stop;out={};peak=0
    for at,p in path:
        v=sign*(p-entry)/entry*10000;peak=max(peak,v)
        levels={'fixed':stop,'breakeven':max(stop,0) if peak>=risk_bp else stop,
                'trailing':max(stop,peak-risk_bp) if peak>=risk_bp else stop,
                'tight':stop*.75,'wide':stop*1.25}
        for name,level in levels.items():
            if name not in out and (v<=level or v>=target):out[name]=v-1
    # All variants use identical terminal horizon; never assume an unobserved exit.
    for name in levels:out.setdefault(name,v-1)
    return out

"""Offline chronological fixed-feature logistic baseline; research only."""
import math,statistics

def fit(rows,steps=120):
    # Train-only scaling; small L2 penalty, no tuning on holdout.
    cols=list(zip(*(x for x,y in rows)))
    means=[statistics.mean(c) for c in cols];scales=[max(statistics.pstdev(c),1e-9) for c in cols]
    def z(x):return [1.]+[(v-m)/s for v,m,s in zip(x,means,scales)]
    train=[(z(x),y) for x,y in rows];w=[0.]*(len(means)+1)
    def prob(v):return 1/(1+math.exp(-max(-30,min(30,sum(a*b for a,b in zip(v,w))))))
    for _ in range(steps):
        g=[0.]*len(w)
        for x,y in train:
            err=prob(x)-y
            for i,v in enumerate(x):g[i]+=err*v
        w=[a-.15*(b/len(train)+(.01*a if i else 0)) for i,(a,b) in enumerate(zip(w,g))]
    return lambda x:prob(z(x))

def research(hist,closes,now):
    out=[]
    for s,target in hist.items():
        base=dict(symbol=s,family='LOCAL_LOGISTIC_H1',horizon=1,usable=False,execution_enabled=False)
        try:
            latest=max(target);origin=closes[s][0]
            names=sorted(k for k,v in hist.items() if k!=s and max(v)==latest)
            def features(t):
                if any(t-i*3600 not in target for i in range(5)):return None
                x=[math.log(target[t]/target[t-3600]),math.log(target[t]/target[t-4*3600])]
                for k in names:
                    v=hist[k]
                    if t not in v or t-3600 not in v:return None
                    x.append(math.log(v[t]/v[t-3600]))
                return x
            rows=[]
            for t in sorted(target):
                if t+3600>latest or t+3600 not in target:continue
                x=features(t)
                if x is not None and target[t+3600]!=target[t]:rows.append((t,x,int(target[t+3600]>target[t])))
            x=features(latest)
            if len(rows)<100 or x is None or not names:raise ValueError('Insufficient aligned local history')
            cut=rows[int(len(rows)*.7)][0]
            train=[(x,y) for t,x,y in rows if t+3600<cut];test=[(x,y) for t,x,y in rows if t>=cut]
            if len(train)<60 or len(test)<30 or len({y for x,y in train})<2:raise ValueError('Insufficient purged holdout')
            fn=fit(train);p=[fn(x) for x,y in test];y=[y for x,y in test];prior=statistics.mean(y for x,y in train)
            brier=statistics.mean((a-b)**2 for a,b in zip(p,y));baseline=statistics.mean((prior-b)**2 for b in y)
            hit=statistics.mean((a>=.5)==bool(b) for a,b in zip(p,y));majority=statistics.mean((prior>=.5)==bool(b) for b in y)
            passed=baseline>0 and brier<baseline*.95 and hit>=.55 and hit>majority and 0<=now-origin<=300
            out.append(dict(base,origin_utc=origin,train_count=len(train),test_count=len(test),brier=brier,baseline_brier=baseline,
                holdout_hit=hit,baseline_hit=majority,probability_up=fn(x),research_gate_passed=passed,reason='Research only; no dispatch promotion'))
        except (ValueError,TypeError,KeyError,ArithmeticError) as ex:out.append(dict(base,reason=str(ex)))
    return out

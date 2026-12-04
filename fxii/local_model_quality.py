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

def boosted_stumps(rows,steps=12):
    """Small deterministic gradient-boosted logistic stumps; train only."""
    prior=min(.999,max(.001,statistics.mean(y for x,y in rows)))
    intercept=math.log(prior/(1-prior))
    xs=[x for x,y in rows];ys=[y for x,y in rows]
    logits=[intercept]*len(rows);trees=[]
    def sigmoid(z):return 1/(1+math.exp(-max(-30,min(30,z))))
    thresholds=[]
    for j in range(len(xs[0])):
        v=sorted(x[j] for x in xs)
        for f in (.2,.4,.6,.8):
            thresholds.append((j,v[min(len(v)-1,int(len(v)*f))]))
    for _ in range(steps):
        residual=[y-sigmoid(z) for y,z in zip(ys,logits)]
        best=None
        for j,t in thresholds:
            left=[i for i,x in enumerate(xs) if x[j]<=t];right=[i for i,x in enumerate(xs) if x[j]>t]
            if min(len(left),len(right))<10:continue
            l=statistics.mean(residual[i] for i in left);r=statistics.mean(residual[i] for i in right)
            gain=len(left)*l*l+len(right)*r*r
            if best is None or gain>best[0]:best=(gain,j,t,l,r)
        if best is None:break
        _,j,t,l,r=best;trees.append((j,t,.5*l,.5*r))
        logits=[z+(.5*l if x[j]<=t else .5*r) for x,z in zip(xs,logits)]
    return lambda x:sigmoid(intercept+sum(l if x[j]<=t else r for j,t,l,r in trees))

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
            boost=boosted_stumps(train)
            alternatives=[]
            for name,model in (('BOOSTED_STUMPS',boost),('FIXED_ENSEMBLE',lambda v:(fn(v)+boost(v))/2)):
                guesses=[model(v) for v,_ in test];err=statistics.mean((a-b)**2 for a,b in zip(guesses,y));acc=statistics.mean((a>=.5)==bool(b) for a,b in zip(guesses,y))
                alternatives.append(dict(family=name,holdout_hit=acc,brier=err,probability_up=model(x),research_gate_passed=baseline>0 and err<baseline*.95 and acc>=.55 and acc>majority and 0<=now-origin<=300,execution_enabled=False))
            # Fixed prospective benchmark hypotheses, not selected on holdout.
            for name,model in (('MOMENTUM_BASELINE',lambda v:float(v[0]>0)),('MEAN_REVERSION_BASELINE',lambda v:float(v[0]<0))):
                guesses=[model(v) for v,_ in test];err=statistics.mean((a-b)**2 for a,b in zip(guesses,y));acc=statistics.mean((a>=.5)==bool(b) for a,b in zip(guesses,y))
                alternatives.append(dict(family=name,holdout_hit=acc,brier=err,probability_up=None,research_gate_passed=False,execution_enabled=False))
            benchmarks=[v for v in alternatives if v['family'].endswith('_BASELINE')]
            benchmark_hit=max(v['holdout_hit'] for v in benchmarks);benchmark_brier=min(v['brier'] for v in benchmarks)
            passed=passed and hit>benchmark_hit and brier<benchmark_brier
            for v in alternatives:
                if not v['family'].endswith('_BASELINE'):
                    v['research_gate_passed']=bool(v['research_gate_passed'] and v['holdout_hit']>benchmark_hit and v['brier']<benchmark_brier)
            # Same direction of 1h and 4h movement is a simple momentum regime;
            # opposite direction is a pullback proxy, not a full F_PULLBACK setup.
            regime='PULLBACK_PROXY' if x[0]*x[1]<0 else 'MOMENTUM_OR_FLAT'
            pb=[(v,label) for v,label in train if v[0]*v[1]<0];pt=[(v,label) for v,label in test if v[0]*v[1]<0]
            conditional=dict(train_count=len(pb),test_count=len(pt),probability_up=None,holdout_hit=None)
            if len(pb)>=60 and len(pt)>=30 and len({label for v,label in pb})==2:
                pf=fit(pb);conditional.update(holdout_hit=statistics.mean((pf(v)>=.5)==bool(label) for v,label in pt),probability_up=pf(x) if regime=='PULLBACK_PROXY' else None)
            out.append(dict(base,origin_utc=origin,train_count=len(train),test_count=len(test),brier=brier,baseline_brier=baseline,
                holdout_hit=hit,baseline_hit=majority,benchmark_hit_max=benchmark_hit,benchmark_brier_min=benchmark_brier,probability_up=fn(x),research_gate_passed=passed,alternatives=alternatives,regime=regime,pullback_proxy=conditional,reason='Research only; no dispatch promotion'))
        except (ValueError,TypeError,KeyError,ArithmeticError) as ex:out.append(dict(base,reason=str(ex)))
    return out

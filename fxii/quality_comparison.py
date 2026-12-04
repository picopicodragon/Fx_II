"""Independent research diagnostics. Never route orders or change entry/exit decisions."""
from collections import defaultdict
import math,statistics
from .quality_phase2 import POLICY,HORIZONS,forecasts,risk

STRATEGY_HORIZONS={'A_TREND':(240,1440,10080),'B_LEAD':(15,60),'C_REVERSAL':(60,240,1440),'D_CARRY':(1440,10080),'E_ROLLOVER':(15,60,1440),'F_PULLBACK':(15,60,240,1440)}

def calibrated_test(samples):
    # Samples must be in chronological nonoverlapping order, labels matured.
    # Fixed chronological train/test split; no fitted value used for orders.
    n=len(samples);cut=int(n*.7)
    train,test=samples[:cut],samples[cut:]
    result=dict(count=n,train_count=len(train),test_count=len(test),candidate_pct=None,raw_brier=None,calibrated_brier=None,holdout_passed=False,execution_enabled=False)
    if min(len(train),len(test))<30:return result
    p=(sum(y for _,y in train)+1)/(len(train)+2)
    raw=statistics.mean((x-y)**2 for x,y in test)
    adjusted=statistics.mean((p-y)**2 for _,y in test)
    result.update(candidate_pct=100*p,raw_brier=raw,calibrated_brier=adjusted,holdout_passed=adjusted<raw)
    return result

def integration(latest,models,now):
    out=[]
    for s,kinds in sorted(latest.items()):
        f=kinds.get('fundamental');t=kinds.get('technical')
        for strategy,hs in STRATEGY_HORIZONS.items():
            for h in hs:
                row=dict(symbol=s,strategy=strategy,horizon_minutes=h,direction='UNKNOWN',technical=None,fundamental=None,lead=None,score=None,execution_enabled=False,reason='fresh independent horizon evidence required')
                out.append(row)
                if not f or not t or any(not 0<=now-v['at']<min(7200,h*60) for v in (f,t)):continue
                # Forecasts must still be live and originate close together;
                # do not compare two different future target windows as one.
                if abs(f['at']-t['at'])>min(300,h*60/4):
                    row['reason']='forecast origins not sufficiently aligned';continue
                a,b=(forecasts(v.get('horizon_forecasts'))[str(h)] for v in (t,f))
                row.update(technical=a,fundamental=b)
                if any(v.get('assessment')!='sufficient' or any(risk(flag)>=2 for flag in v.get('risk_flags',[])) for v in (f,t)):
                    row['reason']='unresolved or material risk';continue
                if any(x['direction']=='UNKNOWN' for x in (a,b)):continue
                if a['direction']!=b['direction']:
                    row['reason']='technical/fundamental horizon disagreement';continue
                if a['direction']=='NEUTRAL':
                    row.update(direction='NEUTRAL',reason='both neutral');continue
                if min(a['confidence'],b['confidence'])<.65:
                    row['reason']='uncalibrated confidence below research threshold';continue
                lead=next((m for m in models if m.get('symbol')==s and m.get('horizon',0)*60==h and m.get('usable') and 0<=now-m.get('close_utc',-1)<=300 and type(m.get('predicted_bp')) in (int,float) and math.isfinite(m['predicted_bp'])),None)
                d=a['direction'];sign=1 if d=='BUY' else -1
                if lead:
                    ld='BUY' if lead['predicted_bp']>0 else 'SELL' if lead['predicted_bp']<0 else 'NEUTRAL'
                    row['lead']=ld
                    if ld!=d:row['reason']='validated lead disagrees';continue
                # Score is agreement strength, not a probability or execution gate.
                row.update(direction=d,score=sign*100*(a['confidence']+b['confidence'])/2,reason='research agreement only' if lead else 'two-source research agreement; lead unavailable')
    return out

def currency_bias(latest,now):
    # Pair-implied votes, not independent macro scores or calibrated probabilities.
    # Use only the same fresh fundamental batch (origin tolerance 60 seconds).
    out=[]
    for h in HORIZONS:
        votes=defaultdict(list)
        entries=[(s,k['fundamental']) for s,k in latest.items() if k.get('fundamental')]
        newest=max((v['at'] for s,v in entries),default=-math.inf)
        for s,v in entries:
            if not 0<=now-v['at']<min(7200,h*60) or newest-v['at']>60 or v.get('assessment')!='sufficient' or any(risk(flag)>=2 for flag in v.get('risk_flags',[])):continue
            f=forecasts(v.get('horizon_forecasts'))[str(h)]
            if f['direction']=='UNKNOWN':continue
            signed={'BUY':1,'SELL':-1,'NEUTRAL':0}[f['direction']]*f['confidence']*100
            votes[s[:3]].append(signed);votes[s[3:]].append(-signed)
        for cur in ('USD','JPY','AUD','MXN'):
            v=votes[cur];out.append(dict(currency=cur,horizon_minutes=h,score=statistics.mean(v) if v else None,pair_count=len(v),execution_enabled=False))
    return out

def report(rows,quotes,now,models):
    from .ai_quality import outcome,evaluate_rows
    old=[];new=[];latest={};paired=defaultdict(list);cal=defaultdict(list);until={}
    for r in sorted(rows,key=lambda v:v['at']):
        m=r['metadata'];s=m['symbol'];k=r['kind'].split(':')[0]
        if m.get('quality_phase')!=POLICY:
            old.append(r);continue
        new.append(r)
        latest.setdefault(s,{})[k]=dict(at=r['at'],assessment=m.get('market_assessment'),risk_flags=m.get('risk_flags',[]),horizon_forecasts=forecasts(m.get('horizon_forecasts')))
        for h in HORIZONS:
            pred=forecasts(m.get('horizon_forecasts'))[str(h)]
            a=outcome(quotes.get(s,[]),r['at'],m.get('market_direction','UNKNOWN'),h,now)
            b=outcome(quotes.get(s,[]),r['at'],pred['direction'],h,now)
            if a['status']=='observed' and b['status']=='observed' and a['hit'] is not None and b['hit'] is not None:
                paired[(s,k,h)].append((a,b))
            key=(s,k,h)
            if b['status']=='observed' and b['hit'] is not None and r['at']>=until.get(key,-math.inf):
                # outcome uses first sampled endpoints, up to 120s later.
                until[key]=r['at']+h*60+120
                bucket=min(9,int(pred['confidence']*10))*10
                cal[(*key,bucket)].append((pred['confidence'],int(b['hit'])))
    groups=[]
    for (s,k,h),rs in sorted(paired.items()):
        groups.append(dict(symbol=s,kind=k,horizon_minutes=h,count=len(rs),
            baseline_hit_pct=100*statistics.mean(a['hit'] for a,b in rs),phase2_hit_pct=100*statistics.mean(b['hit'] for a,b in rs),
            baseline_net_bp=statistics.mean(a['net_spread_bp'] for a,b in rs),phase2_net_bp=statistics.mean(b['net_spread_bp'] for a,b in rs)))
    return dict(policy=POLICY,execution_enabled=False,phase1_count=len(old),phase2_count=len(new),
        phase1=evaluate_rows(old,quotes,now),phase2=evaluate_rows(new,quotes,now,horizon_specific=True),
        paired=groups,calibration_holdout=[dict(symbol=s,kind=k,horizon_minutes=h,bucket=b,**calibrated_test(rs)) for (s,k,h,b),rs in sorted(cal.items())],
        latest=latest,integration=integration(latest,models,now),currency_bias=currency_bias(latest,now),
        basis='phase1 historical cohort, phase2 prospective horizon cohort; paired comparison uses baseline direction from same phase2 request and identical quote endpoints; no trade promotion')

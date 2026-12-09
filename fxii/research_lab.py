"""Research-only audit, validation and generation registry. No broker or AI imports.

All bp results are fixed-notional price-return research, not account returns.
Historic replays are exploratory; only frozen prospective cohorts support promotion.
"""
import json
import math
import random
import statistics as st
from collections import defaultdict
from statistics import NormalDist

DAY=86400
POLICY='lab-v1; fixed-notional daily signal proxy; nominal swap; no execution'
SCHEMA="""
CREATE TABLE IF NOT EXISTS lab_attempts(id INTEGER PRIMARY KEY,account INTEGER,server TEXT,at REAL,source TEXT,rule TEXT,status TEXT,detail TEXT);
CREATE TABLE IF NOT EXISTS lab_reviews(account INTEGER,server TEXT,rule TEXT,at REAL,model TEXT,status TEXT,detail TEXT,PRIMARY KEY(account,server,rule));
CREATE TABLE IF NOT EXISTS lab_registry(account INTEGER,server TEXT,group_id TEXT,champion TEXT,at REAL,PRIMARY KEY(account,server,group_id));
CREATE TABLE IF NOT EXISTS lab_events(id INTEGER PRIMARY KEY,account INTEGER,server TEXT,at REAL,group_id TEXT,rule TEXT,event TEXT,detail TEXT);
CREATE TABLE IF NOT EXISTS lab_reports(account INTEGER,server TEXT,day INTEGER,at REAL,detail TEXT,PRIMARY KEY(account,server,day));
CREATE TABLE IF NOT EXISTS lab_costs(account INTEGER,server TEXT,rule TEXT,symbol TEXT,at REAL,swap_bp REAL,PRIMARY KEY(account,server,rule,symbol,at));
CREATE TABLE IF NOT EXISTS lab_retired(account INTEGER,server TEXT,rule TEXT,at REAL,reason TEXT,PRIMARY KEY(account,server,rule));
CREATE TABLE IF NOT EXISTS lab_walk(account INTEGER,server TEXT,group_id TEXT,at REAL,detail TEXT,PRIMARY KEY(account,server,group_id));
CREATE TABLE IF NOT EXISTS lab_replay(account INTEGER,server TEXT,rule TEXT,at REAL,detail TEXT,PRIMARY KEY(account,server,rule));
CREATE INDEX IF NOT EXISTS lab_attempt_lookup ON lab_attempts(account,server,rule);
"""
def encode(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def audit(db,key,at,source,rule,status,detail):
    db.execute('INSERT INTO lab_attempts(account,server,at,source,rule,status,detail) VALUES(?,?,?,?,?,?,?)',(*key,at,source,rule,status,encode(detail)))
def valid(x):return type(x) in (float,int) and math.isfinite(x)
def daily(rows,field='stress_bp'):
    # Cluster by realized UTC date; no independence assumed between currency pairs.
    d=defaultdict(list)
    for r in rows:
        if r['status']=='closed' and valid(r[field]):
            t=r.get('exit_at') or r['at']
            d[int(t//DAY)].append(r[field])
    return {k:st.mean(v) for k,v in sorted(d.items())}
def sharpe(x):
    return st.mean(x)/st.stdev(x) if len(x)>1 and st.stdev(x)>0 else None
def hac_t(x,lag=5):
    if len(x)<20:return None
    n=len(x);m=st.mean(x);z=[v-m for v in x]
    var=sum(v*v for v in z)/n
    for j in range(1,min(lag,n-1)+1):
        var+=2*(1-j/(lag+1))*sum(z[i]*z[i-j] for i in range(j,n))/n
    return m*math.sqrt(n/var) if var>0 else None
def dsr(x,trials,dispersion):
    # Bailey & Lopez de Prado: unannualized Sharpe and raw kurtosis.
    # Full attempted count and dispersion floor are conservative approximations.
    n=len(x);sr=sharpe(x)
    if n<30 or sr is None or not valid(dispersion) or trials<2:return None
    mean=st.mean(x);sd=math.sqrt(st.mean((v-mean)**2 for v in x))
    skew=st.mean(((v-mean)/sd)**3 for v in x)
    kurt=st.mean(((v-mean)/sd)**4 for v in x)
    normal=NormalDist();gamma=.5772156649
    benchmark=max(dispersion,1/math.sqrt(n-1))*((1-gamma)*normal.inv_cdf(1-1/trials)+gamma*normal.inv_cdf(1-1/(trials*math.e)))
    variance=1-skew*sr+(kurt-1)*sr*sr/4
    return normal.cdf((sr-benchmark)*math.sqrt(n-1)/math.sqrt(variance)) if variance>0 else None
def bootstrap(x,seed=20261208,reps=400,block=5):
    if len(x)<30:return None
    rng=random.Random(seed);n=len(x);means=[]
    for _ in range(reps):
        y=[]
        while len(y)<n:
            i=rng.randrange(n);y.extend(x[(i+j)%n] for j in range(block))
        means.append(st.mean(y[:n]))
    means.sort()
    return [means[int(reps*.025)],means[int(reps*.975)]]
def regime(f):
    adx=f.get('adx');atr=f.get('talib_atr_bp')
    return ('trend' if adx>=25 else 'range')+('/high_vol' if atr>=15 else '/low_vol') if valid(adx) and valid(atr) else 'unknown'
def portfolio_proxy(x):
    # Review only: daily signal-return proxy. Never returns lots or leverage.
    if len(x)<30 or st.stdev(x)<=0:return dict(volatility=None,vol_scale=None,quarter_kelly=None)
    y=[v/10000 for v in x];vol=st.stdev(y)*math.sqrt(252)
    return dict(volatility=vol,vol_scale=min(1,.12/vol),quarter_kelly=max(0,min(.30,st.mean(y)/(4*st.variance(y)))))
def stats(rows):
    x=list(daily(rows).values());s=sharpe(x)
    return dict(n=sum(r['status']=='closed' for r in rows),days=len(x),mean=st.mean(x) if x else None,
                sharpe_annual_proxy=s*math.sqrt(252) if s is not None else None)
def cohort(rows,lo,hi):
    return [r for r in rows if lo<=r['at']<hi and (r.get('exit_at') or r['at']+r.get('horizon',24)*3600)<hi]
def windows(rows,created):
    # Six predeclared 14-day out-of-sample blocks, no retuning of the tested rule.
    return [dict(start=created+(28+14*i)*DAY,end=created+(42+14*i)*DAY,**stats(cohort(rows,created+(28+14*i)*DAY,created+(42+14*i)*DAY))) for i in range(6)]
def diagnostics(rows,rule,now,attempts,dispersion,review,regimes):
    start=rule['created'];test=cohort(rows,start+28*DAY,min(now,start+112*DAY))
    hold=cohort(rows,start+14*DAY,start+28*DAY)
    train=cohort(rows,start,start+14*DAY)
    x=list(daily(test).values());s=stats(hold);w=windows(rows,start)
    d=dsr(x,attempts,dispersion);t=hac_t(x);ci=bootstrap(x)
    frozen=[r for r in rows if r['at']<min(now,start+112*DAY)]
    closed=[r for r in frozen if r['status']=='closed']
    missing=sum(r['status']=='missing' for r in frozen)
    quality=all(valid(r.get('entry_at')) and valid(r.get('exit_at')) and r['at']<r['entry_at']<=r['at']+121 and r['entry_at']<=r['exit_at']<=r['at']+r.get('horizon',24)*3600+120 and r['exit_at']>=r['at']+r.get('horizon',24)*3600 and valid(r['net_bp']) and valid(r['stress_bp']) and r['stress_bp']<=r['net_bp'] for r in closed)
    def gate(ok,ready):return 'pass' if ready and ok else 'fail' if ready else 'waiting'
    mature_windows=now>=start+112*DAY and all(v['n']>=10 for v in w)
    g={
      'chronology':gate(quality,bool(closed)),
      'sample':gate(len(closed)>=100 and len(x)>=60, now>=start+112*DAY),
      'cost':gate(bool(x) and st.mean(x)>0 and missing/max(1,len(closed)+missing)<=.10,len(x)>=30),
      'holdout':gate(s['sharpe_annual_proxy'] is not None and s['sharpe_annual_proxy']>.5,s['days']>=10 and s['n']>=30),
      'walk_forward':gate(mature_windows and sum(v['mean'] is not None and v['mean']>0 for v in w)>=5,now>=start+112*DAY),
      'hac_t':gate(t is not None and t>3,t is not None),
      'dsr':gate(d is not None and d>=.95,d is not None),
      'bootstrap':gate(ci is not None and ci[0]>0,ci is not None),
      'independent_ai':('pass' if review and review['status']=='retain' else 'fail' if review and review['status']=='reject' else 'waiting'),
      # Missing nominal rollover references exclude trials above. Actual
      # settlement remains unverified; only research champions are possible.
      'swap_evidence':gate(missing/max(1,len(closed)+missing)<=.10,len(closed)>=30)
    }
    adjusted_p=min(1.,(1-NormalDist().cdf(t))*attempts) if t is not None else None
    g['multiple_tests']=gate(adjusted_p is not None and adjusted_p<.05,adjusted_p is not None)
    peak=equity=dd=0.
    for v in x:equity+=v;peak=max(peak,equity);dd=max(dd,peak-equity)
    g['drawdown']=gate(dd<=200,len(x)>=30)
    state='failed' if 'fail' in g.values() else 'qualified' if all(v in ('pass','not_applicable') for v in g.values()) else 'collecting'
    return dict(id=rule['id'],strategy=rule['strategy'],side=rule['side'],horizon=rule['horizon'],source=rule['source'],created=start,
        gates=g,status=state,train=stats(train),holdout=s,forward=stats(test),dsr=d,hac_t=t,bootstrap_ci=ci,
        windows=w,attempts=attempts,adjusted_p=adjusted_p,missing=missing,regimes=regimes,sizing=portfolio_proxy(x),review=review)

def enrich_costs(db,src,key,now,quote):
    # Quote input provenance is already archived by mature(). Retain nominal
    # cash assumptions separately, including historical missing.
    rows=db.execute("""SELECT t.* FROM trials t LEFT JOIN lab_costs c USING(account,server,rule,symbol,at)
      WHERE t.account=? AND t.server=? AND t.status='closed' AND c.rule IS NULL ORDER BY t.at LIMIT 20000""",key).fetchall()
    cache={}
    for r in rows:
        k=(r['symbol'],r['side'],r['entry_at'],r['exit_at'])
        if k not in cache:
            a=quote(src,key,r['symbol'],r['entry_at'],now);b=quote(src,key,r['symbol'],r['exit_at'],now)
            cache[k]=swap_proxy(src,key,r['symbol'],r['side'],a,b) if a and b and a['at']==r['entry_at'] and b['at']==r['exit_at'] else None
        db.execute('INSERT OR IGNORE INTO lab_costs VALUES(?,?,?,?,?,?)',(*key,r['rule'],r['symbol'],r['at'],cache[k]))

def all_diagnostics(db,key,rules,now):
    records={};disp=[];features={(r['symbol'],r['at']):json.loads(r['features']) for r in db.execute('SELECT symbol,at,features FROM samples WHERE account=? AND server=?',key)}
    for r in db.execute('SELECT t.*,c.swap_bp FROM trials t LEFT JOIN lab_costs c USING(account,server,rule,symbol,at) WHERE t.account=? AND t.server=? ORDER BY t.at,t.symbol',key):
        row=dict(r)
        if row['status']=='closed':
            if row['swap_bp'] is None:
                row['status']='missing'
            else:
                sw=row['swap_bp'];row['net_bp']+=sw;row['stress_bp']+=min(sw,sw*.5)
        records.setdefault(r['rule'],[]).append(row)
    reviews={r['rule']:dict(r) for r in db.execute('SELECT rule,at,model,status,detail FROM lab_reviews WHERE account=? AND server=?',key)}
    for r in rules:
        x=list(daily(cohort(records.get(r['id'],[]),r['created']+28*DAY,min(now,r['created']+112*DAY))).values())
        if len(x)>=30 and (v:=sharpe(x)) is not None:disp.append(v)
    # Existing distinct definitions count even before journal migration; rejected attempts add a conservative trial count.
    attempts=max(2,len(rules)+db.execute("SELECT COUNT(*) FROM lab_attempts WHERE account=? AND server=? AND status IN ('invalid','duplicate','capacity','failed')",key).fetchone()[0])
    dispersion=st.stdev(disp) if len(disp)>=2 else None
    out=[]
    for r in rules:
        rows=records.get(r['id'],[]);groups=defaultdict(list)
        for row in rows:
            groups[regime(features.get((row['symbol'],row['at']),{}))].append(row)
        out.append(diagnostics(rows,r,now,attempts,dispersion,reviews.get(r['id']),{k:stats(v) for k,v in groups.items()}))
    return out,records

def group(r):return r['strategy']+'/'+r['side']+'/'+str(r['horizon'])
def event(db,key,now,g,rule,name,detail):
    db.execute('INSERT INTO lab_events(account,server,at,group_id,rule,event,detail) VALUES(?,?,?,?,?,?,?)',(*key,now,g,rule,name,encode(detail)))
def register(db,key,rules,diag,records,now):
    """Only research champions; compare paired realized-day outcomes, no order route."""
    byid={r['id']:r for r in diag}
    for r in rules:
        if r['feature']=='baseline':
            if db.execute('INSERT OR IGNORE INTO lab_registry VALUES(?,?,?,?,?)',(*key,group(r),r['id'],now)).rowcount:
                event(db,key,now,group(r),r['id'],'baseline',{})
    for row in db.execute('SELECT * FROM lab_registry WHERE account=? AND server=?',key).fetchall():
        g=row['group_id']; incumbent=row['champion'];base=byid.get(incumbent)
        if not base:continue
        original=next((r for r in rules if group(r)==g and r['feature']=='baseline'),None)
        monitoring=list(daily(cohort(records.get(incumbent,[]),max(row['at'],now-30*DAY),now)).values())
        deteriorated=len(monitoring)>=20 and st.mean(monitoring)<0
        if original and incumbent!=original['id'] and (base['status']=='failed' or deteriorated):
            db.execute('UPDATE lab_registry SET champion=?,at=? WHERE account=? AND server=? AND group_id=?',(original['id'],now,*key,g))
            event(db,key,now,g,incumbent,'demoted',{'fallback':original['id'],'deteriorated':deteriorated});continue
        demoted={v[0] for v in db.execute("SELECT rule FROM lab_events WHERE account=? AND server=? AND event='demoted'",key)}
        for r in sorted(diag,key=lambda v:v['id']):
            if group(r)!=g or r['id'] in demoted or r['id']==incumbent or r['status']!='qualified':continue
            # Challenge only using data after candidate's frozen holdout.
            lo=max(r['created']+28*DAY,base['created']+28*DAY)
            # Do not extend the validation interval after a failed comparison.
            hi=r['created']+112*DAY
            a=daily(cohort(records.get(r['id'],[]),lo,hi));b=daily(cohort(records.get(incumbent,[]),lo,hi))
            common=sorted(a.keys()&b.keys())
            if len(common)<60 or len(common)/max(len(a),len(b),1)<.8:continue
            delta=[a[k]-b[k] for k in common];ci=bootstrap(delta);t=hac_t(delta)
            # Additional familywise guard; use normal tail as asymptotic diagnostic.
            if ci and ci[0]>0 and t is not None and t>3 and (1-NormalDist().cdf(t))*r['attempts']<.05:
                db.execute('UPDATE lab_registry SET champion=?,at=? WHERE account=? AND server=? AND group_id=?',(r['id'],now,*key,g))
                event(db,key,now,g,r['id'],'research_promoted',{'previous':incumbent,'paired_days':len(common),'delta_ci':ci});break

def walk_forward(records,rules,now):
    # Expanding historical availability is not a genuine unseen test once explored.
    # Freeze the 28d train / 7d test schedule; train-only rule selection inside folds.
    # Rules created after the fold starts are excluded.
    result={}
    groups=defaultdict(list)
    for r in rules:groups[group(r)].append(r)
    end=int(now//DAY)*DAY-2*DAY
    for g,rs in groups.items():
        folds=[]
        for i in range(6):
            lo=end-(6-i)*7*DAY;hi=lo+7*DAY
            ranked=[]
            for r in rs:
                if r['created']>lo-28*DAY:continue
                tr=stats(cohort(records.get(r['id'],[]),lo-28*DAY,lo))
                if tr['n']>=10 and tr['mean'] is not None:ranked.append((tr['mean'],r['id']))
            winner=max(ranked)[1] if ranked else None
            folds.append(dict(start=lo,end=hi,rule=winner,**stats(cohort(records.get(winner,[]),lo,hi))))
        result[g]=dict(folds=folds,profitable=sum(v['mean'] is not None and v['mean']>0 for v in folds),completed=sum(v['n']>=10 for v in folds),scope='exploratory historical train-only fold selection')
    return result

def swap_proxy(src,key,symbol,side,a,b):
    # Manual references are only assumptions, never actual verified settlement.
    # Calculate nominal NY17 obligations, with Wednesday triple credit; unknown
    # holidays not reconstructed. Per 10k base, quote currency; no JPY conversion.
    from datetime import datetime,timedelta
    from zoneinfo import ZoneInfo
    ny=ZoneInfo('America/New_York')
    start=datetime.fromtimestamp(a['at'],ny);end=datetime.fromtimestamp(b['at'],ny)
    d=start.date();total=0.;credits=0
    try:
        while d<=end.date():
            cut=datetime(d.year,d.month,d.day,17,tzinfo=ny).timestamp()
            if d.weekday()<5 and a['at']<cut<=b['at']:
                row=src.execute('SELECT data FROM manual_swap_history WHERE account=? AND server=? AND at<=? AND at>? ORDER BY at DESC LIMIT 1',(*key,cut,cut-48*3600)).fetchone()
                if not row:return None
                value=json.loads(row[0]);amt=float(value['pairs'][symbol][side.lower()])
                if value['basis'] not in ('assume_daily','confirmed_daily') or not math.isfinite(amt):return None
                count=3 if d.weekday()==2 else 1;credits+=count;total+=count*amt
            d+=timedelta(days=1)
        return total/((a['bid']+a['ask'])/2) # amount/10k base -> bp
    except (ValueError,KeyError,TypeError):return None
    except Exception as e:
        # older source or absent history cannot establish evidence.
        import sqlite3
        if isinstance(e,sqlite3.Error):return None
        raise

def replay(db,src,key,rules,now,quote):
    """Replay archived decision-time features with real subsequent bid/ask.
    Fixed horizon, nonoverlap per pair, price-only. No retrospective promotion.
    Bounded daily run on up to 90 days of archived data.
    """
    samples=[dict(r) for r in db.execute('SELECT * FROM samples WHERE account=? AND server=? AND at BETWEEN ? AND ? ORDER BY at,symbol',(*key,now-90*DAY,now-24*3600-120))]
    for s in samples:s['features']=json.loads(s['features']);s['eligible']={tuple(v) for v in json.loads(s['eligible'])}
    cache={}
    def q(sym,t):
        k=(sym,t)
        if k not in cache:cache[k]=quote(src,key,sym,t,now)
        return cache[k]
    recordsets={};swap_cache={}
    for r in rules:
        rows=[];last={}
        for s in samples:
            sym=s['symbol'];at=s['at'];f=s['features'];h=r['horizon']*3600
            if r['strategy']!='DISCOVERY' and (r['strategy'],r['side']) not in s['eligible']:continue
            v=f.get(r['feature'])
            if r['feature']!='baseline' and (not valid(v) or not (v>=r['threshold'] if r['op']=='ge' else v<=r['threshold'])):continue
            if at<last.get(sym,0):continue
            last[sym]=at+h
            a,b=q(sym,at+.001),q(sym,at+h)
            if not a or not b:rows.append(dict(at=at,status='missing'));continue
            mid=(a['ask']+a['bid'])/2
            raw=(b['bid']-a['ask'] if r['side']=='BUY' else a['bid']-b['ask'])/mid*10000
            spread=((a['ask']-a['bid'])+(b['ask']-b['bid']))/2/mid*10000
            ck=(sym,r['side'],a['at'],b['at'])
            if ck not in swap_cache:swap_cache[ck]=swap_proxy(src,key,sym,r['side'],a,b)
            sw=swap_cache[ck]
            rows.append(dict(at=at,exit_at=b['at'],horizon=r['horizon'],status='closed',net_bp=raw-1,stress_bp=raw-spread-2,swap_bp=sw))
        recordsets[r['id']]=[dict(v,net_bp=v['net_bp']+v['swap_bp'],stress_bp=v['stress_bp']+min(v['swap_bp'],v['swap_bp']*.5)) if v['status']=='closed' and v['swap_bp'] is not None else dict(v,status='missing') for v in rows]
        known=[v for v in rows if v['status']=='closed' and v['swap_bp'] is not None]
        swapstress=[v['stress_bp']+min(v['swap_bp'],v['swap_bp']*.5) for v in known]
        result=dict(**stats(rows),missing=sum(v['status']=='missing' for v in rows),first=samples[0]['at'] if samples else None,last=samples[-1]['at'] if samples else None,
            swap_known=len(known),swap_stress_mean=st.mean(swapstress) if swapstress else None,scope='archived features; fixed horizon; nominal unverified swap; exploratory')
        db.execute('INSERT OR REPLACE INTO lab_replay VALUES(?,?,?,?,?)',(*key,r['id'],now,encode(result)))
    for g,v in walk_forward(recordsets,rules,now).items():
        db.execute('INSERT OR REPLACE INTO lab_walk VALUES(?,?,?,?,?)',(*key,g,now,encode(v)))

def retire(db,key,rules,diag,now):
    # Keep lifetime definitions and outcomes. Retire only after sufficient evidence,
    # never a baseline/champion, and preserve at least one slot for each family.
    champions={r[0] for r in db.execute('SELECT champion FROM lab_registry WHERE account=? AND server=?',key)}
    byid={r['id']:r for r in rules}
    for r in diag:
        if r['id'] not in champions and byid[r['id']]['feature']!='baseline' and r['status']=='failed' and now>=r['created']+112*DAY:
            if db.execute('INSERT OR IGNORE INTO lab_retired VALUES(?,?,?,?,?)',(*key,r['id'],now,'failed frozen gates')).rowcount:
                event(db,key,now,group(r),r['id'],'retired',{'gates':r['gates']})

def legacy_backtest(src,key,now,quote):
    """Replay archived eligibility, candidate ranking, fixed SL/TP/deadline.
    Not equivalent to original dynamic exits, equity/lot/margin, or 14 variants.
    Exact candidate creation and ranking evidence required; never fabricate missing bars.
    """
    import sqlite3
    try:
        observations=src.execute("SELECT at,data FROM strategy_evaluations WHERE account=? AND server=? AND at BETWEEN ? AND ? ORDER BY at",(*key,now-90*DAY,now-120)).fetchall()
    except sqlite3.OperationalError:return []
    groups=defaultdict(list);until={}
    for e in observations:
        at=e['at'];cycle=json.loads(e['data']);eligible=defaultdict(list)
        for x in cycle.get('candidates',[])+cycle.get('shadow_candidates',[]):
            if x.get('eligible') is True and valid(x.get('score_jpy')) and x.get('side') in ('BUY','SELL') and x.get('symbol') in ('USDJPY','MXNJPY','AUDJPY','AUDUSD') and isinstance(x.get('plan'),dict):
                eligible[x['strategy']].append(x)
        for strategy,candidates in eligible.items():
            if at<until.get(strategy,0):continue
            x=max(candidates,key=lambda v:(v['score_jpy'],v['symbol'],v['side']));sym=x['symbol'];side=x['side']
            plan=x['plan'];sl=plan.get('sl');tp=plan.get('tp')
            deadline=x.get('exit_target')
            if not valid(deadline):
                pred=x.get('prediction') or {};end=pred.get('close_utc')
                deadline=end+3600 if valid(end) else at+x['hours']*3600 if valid(x.get('hours')) else None
            if valid(deadline) and deadline+120>now:continue
            if not all(valid(v) for v in (sl,tp,deadline)) or not at<deadline<=at+7*DAY:
                groups[strategy].append(dict(at=at,status='missing'));continue
            a=quote(src,key,sym,at+.001,now)
            until[strategy]=deadline
            if not a:
                groups[strategy].append(dict(at=at,status='missing'));continue
            ep=a['ask'] if side=='BUY' else a['bid'];mid=(a['ask']+a['bid'])/2
            if not (sl<ep<tp if side=='BUY' else tp<ep<sl):
                groups[strategy].append(dict(at=at,status='missing'));continue
            last=a['at'];b=None
            for q in src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at>? AND at<=? ORDER BY at',(*key,sym,last,deadline+120)):
                if not (0<q['bid']<=q['ask']) or q['at']-last>180:break
                last=q['at'];px=q['bid'] if side=='BUY' else q['ask']
                if q['at']>=deadline or (px<=sl or px>=tp if side=='BUY' else px>=sl or px<=tp):
                    b=q;break
            if not b:
                groups[strategy].append(dict(at=at,status='missing'));continue
            until[strategy]=b['at']
            raw=(b['bid']-ep if side=='BUY' else ep-b['ask'])/mid*10000
            spread=((a['ask']-a['bid'])+(b['ask']-b['bid']))/2/mid*10000
            sw=swap_proxy(src,key,sym,side,a,b)
            if sw is None:
                groups[strategy].append(dict(at=at,status='missing'));continue
            groups[strategy].append(dict(at=at,exit_at=b['at'],status='closed',net_bp=raw-1+sw,stress_bp=raw-spread-2+min(sw,sw*.5)))
    names=('A_TREND','B_LEAD','C_REVERSAL','D_CARRY','E_ROLLOVER','F_PULLBACK','G_FUND','H_TECH','I_HORIZON','J_DIVERGENCE','K_PROPAGATION','L_ADAPTIVE')
    return [dict(strategy=k,**stats(groups[k]),missing=sum(v['status']=='missing' for v in groups[k]),scope='archived candidate selection + fixed SL/TP/deadline; exploratory') for k in names]

def daily_cycle(db,src,key,rules,now,quote):
    day=int(now//DAY)
    if db.execute('SELECT 1 FROM lab_reports WHERE account=? AND server=? AND day=?',(*key,day)).fetchone():return
    enrich_costs(db,src,key,now,quote)
    diag,records=all_diagnostics(db,key,rules,now)
    retired_before={r[0] for r in db.execute('SELECT rule FROM lab_retired WHERE account=? AND server=?',key)}
    register(db,key,[r for r in rules if r['id'] not in retired_before],[r for r in diag if r['id'] not in retired_before],records,now)
    retire(db,key,rules,diag,now)
    retired={r[0] for r in db.execute('SELECT rule FROM lab_retired WHERE account=? AND server=?',key)}
    replay(db,src,key,[r for r in rules if r['id'] not in retired],now,quote)
    q=defaultdict(lambda:[0,0])
    for row in db.execute('SELECT features FROM samples WHERE account=? AND server=? AND at>=?',(*key,now-30*DAY)):
        for name,v in json.loads(row[0]).items():
            q[name][0]+=1;q[name][1]+=int(valid(v))
    result=dict(policy=POLICY,legacy_backtest=legacy_backtest(src,key,now,quote),quality={k:dict(observed=v[0],valid=v[1],missing=v[0]-v[1]) for k,v in q.items()},at=now,execution_enabled=False,diagnostics=diag,
        counts={s:sum(r['status']==s for r in diag) for s in ('collecting','failed','qualified')},
        samples=db.execute('SELECT COUNT(*) FROM samples WHERE account=? AND server=?',key).fetchone()[0])
    db.execute('INSERT INTO lab_reports VALUES(?,?,?,?,?)',(*key,day,now,encode(result)))
def report(db,key):
    r=db.execute('SELECT detail FROM lab_reports WHERE account=? AND server=? ORDER BY day DESC LIMIT 1',key).fetchone()
    out=json.loads(r[0]) if r else dict(policy=POLICY,diagnostics=[],counts={},execution_enabled=False)
    out.update(walk_forward=[dict(group_id=r[0],at=r[1],**json.loads(r[2])) for r in db.execute('SELECT group_id,at,detail FROM lab_walk WHERE account=? AND server=?',key)],
        retired=[dict(r) for r in db.execute('SELECT rule,at,reason FROM lab_retired WHERE account=? AND server=?',key)],
        registry=[dict(r) for r in db.execute('SELECT group_id,champion,at FROM lab_registry WHERE account=? AND server=? ORDER BY group_id',key)],
        events=[dict(r) for r in db.execute('SELECT at,group_id,rule,event,detail FROM lab_events WHERE account=? AND server=? ORDER BY id DESC LIMIT 50',key)],
        attempts=[dict(r) for r in db.execute('SELECT at,source,rule,status,detail FROM lab_attempts WHERE account=? AND server=? ORDER BY id DESC LIMIT 50',key)],
        reviews=[dict(r) for r in db.execute('SELECT rule,at,model,status,detail FROM lab_reviews WHERE account=? AND server=? ORDER BY at DESC LIMIT 100',key)],
        replay=[dict(rule=r[0],at=r[1],**json.loads(r[2])) for r in db.execute('SELECT rule,at,detail FROM lab_replay WHERE account=? AND server=?',key)])
    return out

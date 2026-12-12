"""Prospective, isolated research. Never sends orders or changes existing books."""
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import json
import math
import sqlite3
import statistics
import threading
import time
from pathlib import Path
from . import nextgen_models as models
from . import polymarket as pm
from . import research_lab as lab

SYMBOLS = ('USDJPY','MXNJPY','AUDJPY','AUDUSD')
STRATEGIES = ('A_TREND','B_LEAD','C_REVERSAL','D_CARRY','E_ROLLOVER','F_PULLBACK',
              'G_FUND','H_TECH','I_HORIZON','J_DIVERGENCE','K_PROPAGATION','L_ADAPTIVE')
FEATURES = {'h1_bp':(-1000,1000),'h4_bp':(-2000,2000),'d1_bp':(-5000,5000),
            'adx':(0,100),'trend':(-1,1),'tick_ratio':(0,100),'volume_ratio':(0,100),
            'oi_expanding':(0,1),'cot':(-2,2),'technical':(-1,1),'fundamental':(-1,1),
            'forecast_bp':(-2000,2000)}
FEATURES.update(models.INDICATORS)
FEATURES.update(pm_score=(-100,100),pm_risk=(0,100))
HORIZONS = (1,4,24)
MIN_GROUP = 30
MAX_RULES = 240
SCHEMA = '''
CREATE TABLE IF NOT EXISTS rules(account INTEGER,server TEXT,id TEXT,created REAL,source TEXT,strategy TEXT,feature TEXT,op TEXT,threshold REAL,side TEXT,horizon INTEGER,parent TEXT,note TEXT,PRIMARY KEY(account,server,id));
CREATE TABLE IF NOT EXISTS samples(account INTEGER,server TEXT,symbol TEXT,hour INTEGER,at REAL,features TEXT,eligible TEXT,PRIMARY KEY(account,server,symbol,hour));
CREATE TABLE IF NOT EXISTS trials(account INTEGER,server TEXT,rule TEXT,symbol TEXT,at REAL,horizon INTEGER,side TEXT,status TEXT,reason TEXT,entry_at REAL,exit_at REAL,net_bp REAL,stress_bp REAL,PRIMARY KEY(account,server,rule,symbol,at));
CREATE INDEX IF NOT EXISTS nextgen_pending ON trials(account,server,status,at);
CREATE TABLE IF NOT EXISTS outcomes(account INTEGER,server TEXT,symbol TEXT,hour INTEGER,status TEXT,return_bp REAL,buy_bp REAL,sell_bp REAL,PRIMARY KEY(account,server,symbol,hour));
CREATE TABLE IF NOT EXISTS state(account INTEGER,server TEXT,name TEXT,value TEXT,PRIMARY KEY(account,server,name));
CREATE TABLE IF NOT EXISTS proposals(account INTEGER,server TEXT,at REAL,source TEXT,status TEXT,detail TEXT,PRIMARY KEY(account,server,at,source));
'''
SCHEMA += """CREATE TABLE IF NOT EXISTS lab_early_reviews(account INTEGER,server TEXT,rule TEXT,at REAL,model TEXT,status TEXT,detail TEXT,PRIMARY KEY(account,server,rule));"""
SCHEMA += models.SCHEMA + pm.RESEARCH_SCHEMA + lab.SCHEMA
JST = timezone(timedelta(hours=9))

def finite(value):
    return float(value) if type(value) in (float,int) and math.isfinite(value) else None

def dump(value):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(',',':'))

@contextmanager
def connect(path, readonly=False):
    path=Path(path)
    if not readonly: path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path.resolve().as_uri()+'?mode=ro' if readonly else str(path),uri=readonly,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        if not readonly: db.executescript(SCHEMA)
        yield db
        if not readonly: db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()

def key_for(primary):
    from .manual_swap import identity
    return (identity(primary),primary['server'])

def features(cycle,symbol,extra=None):
    frames=cycle.get('cross_fx',{}).get(symbol,{})
    h=frames.get('H1',{})
    a=cycle.get('participation_inputs',{}).get(symbol,{})
    ctx=(cycle.get('directions',{}).get(symbol) or {})
    def direction(kind):
        v=ctx.get(kind) or {}
        return {'BUY':1,'SELL':-1,'NEUTRAL':0}.get(v.get('direction')) if v.get('assessment')=='sufficient' and v.get('server_verified') is True else None
    f={tf.lower()+'_bp':100*x if (x:=finite(frames.get(tf,{}).get('change_pct'))) is not None else None for tf in ('H1','H4','D1')}
    f.update(adx=h.get('adx'),trend={'UP':1,'DOWN':-1,'FLAT':0}.get(h.get('ema_direction')),
             tick_ratio=(a.get('tick') or {}).get('ratio'),volume_ratio=a.get('volume_ratio'),
             oi_expanding=int(a['oi_expanding']) if type(a.get('oi_expanding')) is bool else None,
             cot=a.get('cot'),technical=direction('technical'),fundamental=direction('fundamental'),forecast_bp=None)
    for m in cycle.get('models',[]):
        if m.get('symbol')==symbol and m.get('family')=='MT4_FX' and m.get('horizon')==1 and m.get('usable') is True:
            f['forecast_bp']=m.get('predicted_bp');break
    f.update({k:v for k,v in (extra or {}).items() if k in models.INDICATORS})
    return {k:v if (v:=finite(f.get(k))) is not None and bounds[0]<=v<=bounds[1] else None for k,bounds in FEATURES.items()}

def add_rule(db,key,now,source,strategy,feature,op,threshold,side,horizon,parent='',note=''):
    spec=dict(strategy=strategy,feature=feature,op=op,threshold=threshold if finite(threshold) is not None else None,side=side,horizon=horizon,parent=parent,note=str(note)[:500])
    def reject(message):
        lab.audit(db,key,now,source,'','invalid',dict(reason=message,spec=spec))
        raise ValueError(message)
    if strategy not in (*STRATEGIES,'DISCOVERY') or side not in ('BUY','SELL') or type(horizon) is not int or horizon not in HORIZONS:
        reject('Invalid strategy/side/horizon')
    if feature=='baseline':
        if strategy not in (*STRATEGIES,'DISCOVERY') or source!='seed' or op!='always' or threshold!=0:reject('Invalid baseline')
    elif feature not in FEATURES or op not in ('ge','le') or finite(threshold) is None or not FEATURES[feature][0]<=threshold<=FEATURES[feature][1]:
        reject('Invalid bounded rule')
    ident=hashlib.sha256(dump([strategy,feature,op,float(threshold),side,horizon]).encode()).hexdigest()[:16]
    if db.execute('SELECT COUNT(*) FROM rules r WHERE account=? AND server=? AND NOT EXISTS (SELECT 1 FROM lab_retired x WHERE x.account=r.account AND x.server=r.server AND x.rule=r.id)',key).fetchone()[0]>=MAX_RULES:
        lab.audit(db,key,now,source,ident,'capacity',spec);return False
    inserted=bool(db.execute('INSERT OR IGNORE INTO rules VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (*key,ident,now,source,strategy,feature,op,float(threshold),side,horizon,str(parent)[:40],str(note)[:500])).rowcount)
    lab.audit(db,key,now,source,ident,'accepted' if inserted else 'duplicate',spec)
    return inserted

def seed(db,key,now):
    if db.execute('SELECT 1 FROM rules WHERE account=? AND server=? LIMIT 1',key).fetchone():return
    for strategy in STRATEGIES:
        for side in ('BUY','SELL'):
            horizon=24 if strategy in ('D_CARRY','E_ROLLOVER') else 4
            add_rule(db,key,now,'seed',strategy,'baseline','always',0,side,horizon)
            filters={'A_TREND':('adx','ge',25),'B_LEAD':('volume_ratio','ge',1.1),'C_REVERSAL':('tick_ratio','ge',1.2),
                     'D_CARRY':('tick_ratio','le',.9),'E_ROLLOVER':('tick_ratio','le',.9),'F_PULLBACK':('adx','ge',25),
                     'G_FUND':('cot','ge' if side=='BUY' else 'le',.05 if side=='BUY' else -.05),
                     'H_TECH':('tick_ratio','ge',1.2),'I_HORIZON':('forecast_bp','ge' if side=='BUY' else 'le',5 if side=='BUY' else -5),
                     'J_DIVERGENCE':('tick_ratio','ge',1.2),'K_PROPAGATION':('volume_ratio','ge',1.1),'L_ADAPTIVE':('adx','ge',20)}
            add_rule(db,key,now,'seed',strategy,*filters[strategy],side,horizon)
    for feature,threshold in [('h1_bp',5),('h4_bp',10),('trend',1),('cot',.05),('forecast_bp',5),('technical',1),('fundamental',1)]:
        for side,op,sign in [('BUY','ge',1),('SELL','le',-1)]:
            add_rule(db,key,now,'seed','DISCOVERY',feature,op,threshold*sign,side,4)
    for feature,threshold in [('tick_ratio',1.2),('volume_ratio',1.1),('oi_expanding',1)]:
        for side in ('BUY','SELL'):add_rule(db,key,now,'seed','DISCOVERY',feature,'ge',threshold,side,4)

def seed_models(db,key,now):
    if not state(db,key,'model_h4_seed_v1'):
        for feature in ('timesfm_h4_bp','timesfm3_h4_bp'):
            for side,op,threshold in [('BUY','ge',5),('SELL','le',-5)]:
                add_rule(db,key,now,'model_seed','I_HORIZON',feature,op,threshold,side,4)
        set_state(db,key,'model_h4_seed_v1',True)
    if state(db,key,'model_seed_v1'):return
    for name,buy,sell in [('talib_rsi',55,45),('talib_adx',25,25),('talib_macd_bp',1,-1),('talib_ema_gap_bp',5,-5),('talib_atr_bp',10,10),('talib_bb_position',.8,.2),('talib_stoch',70,30),('timesfm_bp',5,-5),('timesfm3_bp',5,-5)]:
        for side,op,threshold in [('BUY','ge',buy),('SELL','ge' if name in ('talib_adx','talib_atr_bp') else 'le',sell)]:
            add_rule(db,key,now,'model_seed','DISCOVERY',name,op,threshold,side,1 if name.startswith('timesfm') else 4)
    mappings={
        'A_TREND':('talib_adx',25,25,'ge','ge'),
        'B_LEAD':('talib_macd_bp',1,-1,'ge','le'),
        'C_REVERSAL':('talib_rsi',30,70,'le','ge'),
        'D_CARRY':('talib_atr_bp',15,15,'le','le'),
        'E_ROLLOVER':('talib_atr_bp',15,15,'le','le'),
        'F_PULLBACK':('talib_bb_position',.4,.6,'le','ge'),
        'G_FUND':('talib_ema_gap_bp',5,-5,'ge','le'),
        'H_TECH':('talib_macd_bp',1,-1,'ge','le'),
        'I_HORIZON':('timesfm_bp',5,-5,'ge','le'),
        'J_DIVERGENCE':('talib_stoch',30,70,'le','ge'),
        'K_PROPAGATION':('talib_ema_gap_bp',5,-5,'ge','le'),
        'L_ADAPTIVE':('talib_adx',25,25,'ge','ge')}
    for strategy,(name,buy,sell,bop,sop) in mappings.items():
        horizon=1 if strategy=='I_HORIZON' else 24 if strategy in ('D_CARRY','E_ROLLOVER') else 4
        for side,op,threshold in [('BUY',bop,buy),('SELL',sop,sell)]:
            add_rule(db,key,now,'model_seed',strategy,name,op,threshold,side,horizon)
    for side,op,threshold in [('BUY','ge',5),('SELL','le',-5)]:
        add_rule(db,key,now,'model_seed','I_HORIZON','timesfm3_bp',op,threshold,side,1)
    set_state(db,key,'model_seed_v1',True)

def seed_lab_baselines(db,key,now):
    rows=db.execute("SELECT DISTINCT strategy,side,horizon FROM rules WHERE account=? AND server=?",key).fetchall()
    if not state(db,key,'lab_pm_seed'):
        for feature,threshold in [('pm_score',2),('pm_risk',10)]:
            for side in ('BUY','SELL'):
                add_rule(db,key,now,'local_seed','DISCOVERY',feature,'ge' if side=='BUY' or feature=='pm_risk' else 'le',threshold if side=='BUY' or feature=='pm_risk' else -threshold,side,4)
        set_state(db,key,'lab_pm_seed',True)
    for r in rows:
        if not db.execute("SELECT 1 FROM rules WHERE account=? AND server=? AND strategy=? AND side=? AND horizon=? AND feature='baseline'",(*key,r['strategy'],r['side'],r['horizon'])).fetchone():
            add_rule(db,key,now,'seed',r['strategy'],'baseline','always',0,r['side'],r['horizon'])

def quote(src,key,symbol,target,now):
    r=src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at>=? AND at<=? ORDER BY at LIMIT 1',(*key,symbol,target,min(now,target+120))).fetchone()
    if not r:return None
    b,a=finite(r['bid']),finite(r['ask'])
    return r if b is not None and a is not None and 0<b<=a else None

def mature(db,src,key,now):
    for r in db.execute("SELECT s.* FROM samples s LEFT JOIN outcomes o USING(account,server,symbol,hour) WHERE s.account=? AND s.server=? AND o.hour IS NULL AND s.at+3720<=?",(*key,now)).fetchall():
        a=quote(src,key,r['symbol'],r['at']+0.001,now);b=quote(src,key,r['symbol'],r['at']+3600,now)
        if a and b:
            mid=(a['bid']+a['ask'])/2
            vals=('closed',((b['bid']+b['ask'])/2-mid)/mid*10000,(b['bid']-a['ask'])/mid*10000-1,(a['bid']-b['ask'])/mid*10000-1)
        else:vals=('missing',None,None,None)
        db.execute('INSERT INTO outcomes VALUES(?,?,?,?,?,?,?,?)',(*key,r['symbol'],r['hour'],*vals))
    for r in db.execute("SELECT * FROM trials WHERE account=? AND server=? AND status='pending' AND at+horizon*3600+120<=?",(*key,now)).fetchall():
        a=quote(src,key,r['symbol'],r['at']+0.001,now)
        end=r['at']+r['horizon']*3600
        b=quote(src,key,r['symbol'],end,now)
        if not a or not b:
            vals=('missing','entry/exit quote absent within 120s',None,None,None,None)
        else:
            mid=(a['bid']+a['ask'])/2
            raw=((b['bid']-a['ask']) if r['side']=='BUY' else (a['bid']-b['ask']))/mid*10000
            spread=((a['ask']-a['bid'])+(b['ask']-b['bid']))/2/mid*10000
            # Extra 1 bp friction; stress doubles observed spread + friction. No swap included.
            vals=('closed','price only; swap excluded',a['at'],b['at'],raw-1,raw-spread-2)
        db.execute('UPDATE trials SET status=?,reason=?,entry_at=?,exit_at=?,net_bp=?,stress_bp=? WHERE account=? AND server=? AND rule=? AND symbol=? AND at=?',(*vals,*key,r['rule'],r['symbol'],r['at']))

def capture(db,src,key,now,model_inputs=None,market_inputs=None):
    row=src.execute('SELECT at,data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
    if not row or not 0<=now-row['at']<=180:return 'stale cycle'
    cycle=json.loads(row['data'])
    if cycle.get('market')!='open':return 'market closed'
    rules=db.execute('SELECT * FROM rules r WHERE account=? AND server=? AND created<=? AND NOT EXISTS (SELECT 1 FROM lab_retired x WHERE x.account=r.account AND x.server=r.server AND x.rule=r.id)',(*key,now)).fetchall()
    for symbol in SYMBOLS:
        extra=(model_inputs or {}).get(symbol,{})
        f=features(cycle,symbol,extra if 0<=now-extra.get("origin",0)<=models.MAX_AGE else None)
        if model_inputs is not None and now%3600<models.MAX_AGE and not extra:continue
        pair=(market_inputs or {}).get('pairs',{}).get(symbol,{})
        for field,source in [('pm_score','score'),('pm_risk','risk')]:
            value=finite(pair.get(source))
            if value is not None and FEATURES[field][0]<=value<=FEATURES[field][1]:f[field]=value
        if f['h1_bp'] is None or f['adx'] is None:continue
        # Current minute quote must already have been received; entry uses next strictly prospective quote.
        recent=src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at BETWEEN ? AND ? ORDER BY at DESC LIMIT 1',(*key,symbol,now-120,now)).fetchone()
        if not recent or not 0<recent['bid']<=recent['ask']:continue
        eligible=sorted({(x['strategy'],x['side']) for x in cycle.get('candidates',[])+cycle.get('shadow_candidates',[]) if x.get('symbol')==symbol and x.get('eligible') is True and x.get('strategy') in STRATEGIES and x.get('side') in ('BUY','SELL')})
        if not db.execute('INSERT OR IGNORE INTO samples VALUES(?,?,?,?,?,?,?)',(*key,symbol,int(now//3600),now,dump(f),dump(eligible))).rowcount:continue
        pm.capture(db,key,symbol,now,market_inputs or {})
        for r in rules:
            if r['strategy']!='DISCOVERY' and (r['strategy'],r['side']) not in eligible:continue
            v=f.get(r['feature'])
            if r['feature']!='baseline' and (v is None or not (v>=r['threshold'] if r['op']=='ge' else v<=r['threshold'])):continue
            # No overlapping signals within one rule and pair.
            if db.execute('SELECT 1 FROM trials WHERE account=? AND server=? AND rule=? AND symbol=? AND at>? LIMIT 1',(*key,r['id'],symbol,now-r['horizon']*3600)).fetchone():continue
            db.execute("INSERT INTO trials VALUES(?,?,?,?,?,?,?,'pending','',NULL,NULL,NULL,NULL)",(*key,r['id'],symbol,now,r['horizon'],r['side']))
    return 'observing'

def metrics(rows):
    values=[r['net_bp'] for r in rows];stress=[r['stress_bp'] for r in rows]
    if not values:return dict(n=0,mean=None,stress=None,win=None,drawdown=None)
    peak=equity=dd=0
    for v in values:
        equity+=v;peak=max(peak,equity);dd=max(dd,peak-equity)
    return dict(n=len(values),mean=round(statistics.mean(values),4),stress=round(statistics.mean(stress),4),win=round(sum(v>0 for v in values)/len(values),4),drawdown=round(dd,4))

def evaluate(rows,created,search_count=MAX_RULES):
    # Frozen calendar cohorts; never reassign observations as data accumulates.
    valid=[r for r in rows if r['status']=='closed']
    train=[r for r in valid if r['at']<created+14*86400-24*3600]
    hold=[r for r in valid if created+14*86400<=r['at']<created+28*86400-24*3600]
    forward=[r for r in valid if r['at']>=created+28*86400]
    groups=[metrics(x) for x in (train,hold,forward)]
    # Cross-pair trades are correlated: aggregate per UTC day before conservative consistency test.
    byday={}
    for r in hold+forward:byday.setdefault(int(r['at']//86400),[]).append(r['stress_bp'])
    daily=[statistics.mean(v) for v in byday.values()]
    missing=sum(r['status']=='missing' for r in rows); resolved=len(valid)+missing
    wins=sum(v>0 for v in daily)
    # One-sided sign test on day-clustered stressed returns; Bonferroni over the
    # entire bounded search family. Independence of days is an assumption.
    p_raw=sum(math.exp(math.lgamma(len(daily)+1)-math.lgamma(k+1)-math.lgamma(len(daily)-k+1)-len(daily)*math.log(2)) for k in range(wins,len(daily)+1)) if daily else None
    p_adj=min(1,p_raw*search_count) if p_raw is not None else None
    if any(x['n']<MIN_GROUP for x in groups) or len(daily)<20:status='collecting'
    elif missing/resolved>.10 or any(x['stress']<=0 for x in groups) or wins/len(daily)<.65 or p_adj>.05 or any(x['drawdown']>200 for x in groups):status='failed'
    else:status='research_candidate'
    return dict(status=status,train=groups[0],holdout=groups[1],forward=groups[2],missing=missing,pending=sum(r['status']=='pending' for r in rows),positive_days=wins,test_days=len(daily),sign_p_adjusted=p_adj,aggregate=metrics(valid))

def rules_report(db,key):
    out=[]
    count=max(MAX_RULES,db.execute('SELECT COUNT(*) FROM rules WHERE account=? AND server=?',key).fetchone()[0])
    for r in db.execute('SELECT * FROM rules WHERE account=? AND server=? ORDER BY created,id',key):
        rows=db.execute('SELECT * FROM trials WHERE account=? AND server=? AND rule=? ORDER BY at,symbol',(*key,r['id'])).fetchall()
        out.append(dict(r,**evaluate(rows,r['created'],count)))
    return out

def state(db,key,name,default=None):
    r=db.execute('SELECT value FROM state WHERE account=? AND server=? AND name=?',(*key,name)).fetchone()
    return json.loads(r[0]) if r else default

def set_state(db,key,name,value):
    db.execute('INSERT OR REPLACE INTO state VALUES(?,?,?,?)',(*key,name,dump(value)))

def evolve(db,key,now,ranking):
    # Use only training outcomes for proposal generation, never holdout tuning.
    day=datetime.fromtimestamp(now,JST).date().isoformat()
    if state(db,key,'evolve_day')==day:return
    candidates=[r for r in ranking if r['train']['n']>=MIN_GROUP and r['train']['stress']>0 and r['feature']!='baseline']
    if not candidates:return
    retired={r[0] for r in db.execute('SELECT rule FROM lab_retired WHERE account=? AND server=?',key)}
    candidates=[r for r in candidates if r['id'] not in retired]
    if not candidates:return
    parent=sorted(candidates,key=lambda r:(-r['train']['stress'],r['id']))[int(now//86400)%len(candidates)]
    lower,upper=FEATURES[parent['feature']]
    t=parent['threshold'];step=max(abs(t)*.15,(upper-lower)*.001)
    for sign in (1,-1):
        threshold=round(max(lower,min(upper,t+sign*step)),6)
        if add_rule(db,key,now,'local_search',parent['strategy'],parent['feature'],parent['op'],threshold,parent['side'],parent['horizon'],parent['id'],'Training-only mutation; fresh independent cohorts'):
            set_state(db,key,'evolve_day',day);return
    set_state(db,key,'evolve_day',day)

def legacy(src,key):
    rows=src.execute('SELECT strategy,COUNT(*) n,SUM(pnl) pnl,SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END) winners FROM strategy_trades WHERE account=? AND server=? AND closed IS NOT NULL AND pnl IS NOT NULL GROUP BY strategy',key)
    return [dict(r) for r in rows]

def factor_report(db,key):
    # Per pair: do not pool currencies or confuse missing data with zero.
    out=[];predictions=[]
    for symbol in SYMBOLS:
        rows=[(json.loads(r['features']),r['return_bp']) for r in db.execute("SELECT s.features,o.return_bp FROM samples s JOIN outcomes o USING(account,server,symbol,hour) WHERE s.account=? AND s.server=? AND s.symbol=? AND o.status='closed' ORDER BY s.at",(*key,symbol))]
        for name in FEATURES:
            points=[(f[name],y) for f,y in rows if f.get(name) is not None]
            corr=None
            if len(points)>=30:
                x,y=zip(*points)
                if statistics.stdev(x)>0 and statistics.stdev(y)>0:corr=round(statistics.correlation(x,y),4)
            out.append(dict(symbol=symbol,feature=name,n=len(points),pearson=corr))
        # Same observed targets and sample for baseline and model.
        for name in ('h1_bp','forecast_bp'):
            p=[(f[name],y) for f,y in rows if f.get(name) is not None]
            if p:
                predictions.append(dict(symbol=symbol,model=name,n=len(p),mae=round(statistics.mean(abs(x-y) for x,y in p),4),
                    zero_mae=round(statistics.mean(abs(y) for x,y in p),4),direction_hit=round(sum(x*y>0 for x,y in p)/len(p),4)))
    return out,predictions

def report(path,source,key):
    with connect(path) as db,connect(source,True) as src:
        rules=rules_report(db,key)
        factors,predictions=factor_report(db,key)
        from .interim_audit import report as audit_report
        from .research_continuity import archive,research_archive
        from .research_v5 import report as v5_report, exit_comparison
        from .day13_extended import candidate_replay, portfolio_replay
        return dict(proposal_trigger=state(db,key,'proposal_trigger','waiting'),proposal_evidence=state(db,key,'proposal_evidence_v2',{}),v5=dict(v5_report(Path(path).parent,db,key),exit_comparison=exit_comparison(src,key,time.time()),candidate_replay=candidate_replay(src,key,time.time()),portfolio_replay=portfolio_replay(src,key,time.time())),early_reviews=[dict(r) for r in db.execute('SELECT rule,at,model,status,detail FROM lab_early_reviews WHERE account=? AND server=? ORDER BY at DESC',key)],account_archive=research_archive(db,path,key),strategy_archive=archive(src),interim_audit=audit_report(src,key,Path(path).parent),proposal_status=state(db,key,'proposal_status','waiting'),review_status=state(db,key,'review_status','waiting'),status=state(db,key,'status','waiting for observations'),updated=state(db,key,'updated'),ai_enabled=state(db,key,'ai_enabled',False),
                    ai_status=state(db,key,'ai_status','disabled'),execution_enabled=False,
                    samples=db.execute('SELECT COUNT(*) FROM samples WHERE account=? AND server=?',key).fetchone()[0],
                    rules=rules,legacy=legacy(src,key),factors=factors,predictions=predictions,proposals=[dict(r) for r in db.execute('SELECT at,source,status,detail FROM proposals WHERE account=? AND server=? ORDER BY at DESC LIMIT 10',key)],
                    polymarket=dict(pm.snapshot(Path(path).parent,time.time()),comparison=pm.compare(db,key),retrospective=pm.retrospective(db,key,Path(path).parent)),
                    models=models.summary(db,key,path),lab=lab.report(db,key),policy='prospective_v1; price-only, no swap, research screening not proof')

def offline_cycle(path,source,now):
    """Only previously registered Rakuten demo accounts; no creation or network."""
    with connect(path) as db,connect(source,True) as src:
        db.execute('BEGIN IMMEDIATE')
        keys=db.execute("SELECT DISTINCT account,server FROM rules WHERE account>0 AND server='RakutenSecurities-Demo'").fetchall()
        for row in keys:
            key=tuple(row)
            mature(db,src,key,now);models.settle(db,src,key,now)
            ranking=rules_report(db,key)
            lab.daily_cycle(db,src,key,ranking,now,quote)
            evolve(db,key,now,ranking)
            set_state(db,key,'status','offline: archived research only')

class Worker:
    def __init__(self,engine,path):
        self.engine=engine;self.path=path;self.stop_event=threading.Event();self.archive_at=0
        self.thread=threading.Thread(target=self.run,name='nextgen-research',daemon=True)
    def start(self):self.thread.start()
    def stop(self):self.stop_event.set();self.thread.join(timeout=2)
    def run(self):
        while not self.stop_event.is_set():
            key=None
            try:
                primary=self.engine.bridge.snapshot();key=key_for(primary);now=time.time()
                prior=self.engine.store.get('research_account_identity_v2','')
                current=dump(list(key))
                if prior!=current:
                    if prior:self.engine.store.event('INFO','research_account_changed','Research account changed: '+prior+' -> '+current)
                    self.engine.store.set('research_account_identity_v2',current)
                with connect(self.path) as db,connect(self.engine.store.path,True) as src:
                    row=src.execute('SELECT at,data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
                    due=row and 0<=now-row['at']<=180 and json.loads(row['data']).get('market')=='open' and db.execute('SELECT COUNT(*) FROM samples WHERE account=? AND server=? AND hour=?',(*key,int(now//3600))).fetchone()[0]<len(SYMBOLS)
                inputs=models.prepare(self.path,self.engine,primary,key,now) if due else {}
                archive_due=now-self.archive_at>=300
                if archive_due:
                    try:
                        from .research_v5 import collect
                        collect(Path(self.path).parent,self.engine,primary,now)
                        from .research_v5 import connect as archive_connect
                        from contextlib import closing
                        from .research_completion import quality
                        with closing(archive_connect(Path(self.path).parent)) as archive_db:
                            bad=[r for r in quality(archive_db,now) if not r['healthy'] and r['frame']!='M1']
                        if bad:
                            self.engine.store.event('WARN','research_data_quality', 'Market archive unavailable: '+str(len(bad))+' groups')
                        from .economic_calendar import update_bea
                        update_bea(self.engine.store,now)
                    except (sqlite3.Error,OSError,ValueError,TypeError):
                        self.engine.store.event('WARN','research_v5_archive','Market archive or calendar unavailable')
                now=time.time()
                if self.stop_event.is_set():break
                if key_for(self.engine.bridge.snapshot())!=key:continue
                with connect(self.path) as db,connect(self.engine.store.path,True) as src:
                    db.execute('BEGIN IMMEDIATE');seed(db,key,now);seed_models(db,key,now);seed_lab_baselines(db,key,now);mature(db,src,key,now);models.settle(db,src,key,now)
                    from .research_continuity import inherit_hypotheses
                    inherit_hypotheses(db,key,now)
                    for archived in db.execute("SELECT DISTINCT account,server FROM rules WHERE server=? AND account<>?",(key[1],key[0])).fetchall():
                        old_key=tuple(archived);mature(db,src,old_key,now);models.settle(db,src,old_key,now)
                    set_state(db,key,'status',capture(db,src,key,now,inputs,pm.snapshot(Path(self.path).parent,now)));set_state(db,key,'updated',now)
                    if archive_due:
                        try:
                            from .research_v5 import migrate_samples
                            migrate_samples(Path(self.path).parent,db,src)
                            self.archive_at=now
                        except (sqlite3.Error,OSError,ValueError):
                            self.engine.store.event('WARN','research_v5_archive','Market observation migration unavailable')
                    ranking=rules_report(db,key);evolve(db,key,now,ranking)
                    lab.daily_cycle(db,src,key,ranking,now,quote)
                    enabled=state(db,key,'ai_enabled',False)
                if enabled and not self.stop_event.is_set():
                    from .nextgen_ai import propose,validate_candidate
                    validate_candidate(self.path,self.engine.store,primary,key,ranking,early=True)
                    validate_candidate(self.path,self.engine.store,primary,key,ranking)
                    propose(self.path,self.engine.store,primary,key,ranking)
                    if not self.stop_event.is_set():
                        from .ai_multiprovider import cycle as free_cycle
                        free_cycle(Path(self.path).parent/'ai-multiprovider.sqlite3',self.path,key,ranking,now)
            except Exception as exc:
                # Failure is isolated from existing engine; don't expose secrets.
                try:
                    if key is None:
                        offline_cycle(self.path,self.engine.store.path,time.time())
                    else:
                        with connect(self.path) as db:
                            set_state(db,key,'status','research error: '+type(exc).__name__)
                except Exception:pass
            self.stop_event.wait(120)

"""Optional BigQuery forecasting and local TA-Lib; research only."""
import argparse,json,math,os,re,time,hashlib,sys
from pathlib import Path
from datetime import datetime,timezone
MODELS=('TimesFM 2.5','TimesFM 3.0')
CONTEXT=128
MAX_BYTES=64*1024*1024
DAY_CAP=24
MONTH_CAP=400
CLOUD_MONTHLY_BUDGET_JPY=1000
CLOUD_JOB_ALLOWANCE_JPY=2.5  # operational reservation, not actual billing
MAX_AGE=300
INDICATORS={'talib_rsi':(0,100),'talib_adx':(0,100),'talib_macd_bp':(-2000,2000),'talib_ema_gap_bp':(-2000,2000),'talib_atr_bp':(0,2000),'talib_bb_position':(-10,10),'talib_stoch':(0,100),'timesfm_bp':(-2000,2000),'timesfm3_bp':(-2000,2000),'timesfm_h4_bp':(-2000,2000),'timesfm3_h4_bp':(-2000,2000)}
SCHEMA='''
CREATE TABLE IF NOT EXISTS model_cloud_jobs(id TEXT PRIMARY KEY,account INTEGER,server TEXT,at REAL,project TEXT,model TEXT,status TEXT,bytes_billed INTEGER);
CREATE TABLE IF NOT EXISTS model_forecasts(account INTEGER,server TEXT,symbol TEXT,origin INTEGER,model TEXT,issued REAL,target INTEGER,base REAL,predicted REAL,lo REAL,hi REAL,momentum REAL,status TEXT,actual REAL,PRIMARY KEY(account,server,symbol,origin,model));
'''
SQL="""SELECT symbol,forecast_timestamp,forecast_value,prediction_interval_lower_bound,prediction_interval_upper_bound,ai_forecast_status
FROM AI.FORECAST(
 (SELECT s AS symbol,TIMESTAMP_SECONDS(i*3600) AS ts,p AS price
 FROM UNNEST(@symbols) s WITH OFFSET k
 JOIN UNNEST(@indices) i WITH OFFSET j ON k=j
 JOIN UNNEST(@prices) p WITH OFFSET l ON k=l),
 data_col=>'price',timestamp_col=>'ts',id_cols=>['symbol'],model=>@model,
 context_window=>128,horizon=>4,confidence_level=>0.90)"""

PROJECT_ENV='GOOGLE_CLOUD_PROJECT_ID'

def project_id():
    # Read the current Windows user's persistent variable, not an inherited
    # process/machine value that may be stale or belong to a different project.
    try:
        if sys.platform=='win32':
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment',0,winreg.KEY_READ) as key:
                value,kind=winreg.QueryValueEx(key,PROJECT_ENV)
            if kind not in (winreg.REG_SZ,winreg.REG_EXPAND_SZ):return None
        else:
            value=os.environ.get(PROJECT_ENV)
        value=value.strip() if isinstance(value,str) else ''
        return value if re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]',value) else None
    except (OSError,ValueError,ImportError):return None

def valid_config(v):
    return type(v.get('enabled')) is bool and v.get('model') in MODELS and re.fullmatch(r'[A-Za-z0-9-]{2,40}',v.get('location',''))

def cfg(path):
    p=Path(path).with_name('nextgen-models.json')
    if not p.exists():return {'enabled':False,'status':'not configured','model':MODELS[0]}
    try:
        v=json.loads(p.read_text(encoding='utf-8'))
        if not valid_config(v):raise ValueError()
        # Legacy JSON may contain project; never use it for new cloud jobs.
        c={k:v[k] for k in ('enabled','model','location')}
        if not c['enabled']:return dict(c,status='disabled')
        project=project_id()
        if not project:return dict(c,enabled=False,status=PROJECT_ENV+' missing or invalid')
        return dict(c,project=project,status='configured')
    except (ValueError,TypeError,OSError,AttributeError):return {'enabled':False,'status':'invalid configuration','model':MODELS[0]}

def configure(path,location,model,enabled):
    p=Path(path).with_name('nextgen-models.json')
    v=dict(location=location,model=model,enabled=enabled)
    if not valid_config(v):raise ValueError('Invalid cloud configuration')
    if enabled and not project_id():raise ValueError(PROJECT_ENV+' missing or invalid')
    p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(v),encoding='utf-8');os.replace(tmp,p)

def closed_bars(engine,primary,now):
    from .nextgen_research import SYMBOLS
    result={}
    for symbol,b in engine.bridges().items():
        if symbol not in SYMBOLS:continue
        try:
            q=b.snapshot();offset=b.clock_offset(primary['account'])
            if not q or q.get('symbol')!=symbol or (q['account'],q['server'])!=(primary['account'],primary['server']) or offset not in (7200,10800):continue
            if not 0<=q['age_seconds']<=35 or not 0<=q['quote_age_seconds']<=120 or abs(q['epoch']-offset-now)>120:continue
            bars=b.bars('H1')[-150:]
            if len(bars)<60:continue
            stamps=[r['t']+3600-offset for r in bars]
            if any(y<=x for x,y in zip(stamps,stamps[1:])) or not 0<=now-stamps[-1]<=MAX_AGE:continue
            if any(not all(math.isfinite(r[k]) for k in ('o','h','l','c')) or not 0<r['l']<=min(r['o'],r['c'])<=max(r['o'],r['c'])<=r['h'] for r in bars):continue
            result[symbol]=(stamps[-1],bars)
        except (ValueError,TypeError,KeyError,OSError,ArithmeticError):continue
    return result

def technical(bars):
    import numpy as np
    import talib
    h,l,c=(np.asarray([r[k] for r in bars],dtype=np.float64) for k in ('h','l','c'))
    base=float(c[-1]);upper,_,lower=talib.BBANDS(c,timeperiod=20)
    _,_,hist=talib.MACD(c,fastperiod=12,slowperiod=26,signalperiod=9)
    stoch,_=talib.STOCH(h,l,c,fastk_period=14,slowk_period=3,slowd_period=3)
    out={'talib_rsi':talib.RSI(c,timeperiod=14)[-1],'talib_adx':talib.ADX(h,l,c,timeperiod=14)[-1],
         'talib_macd_bp':hist[-1]/base*10000,'talib_ema_gap_bp':(talib.EMA(c,timeperiod=20)[-1]-talib.EMA(c,timeperiod=50)[-1])/base*10000,
         'talib_atr_bp':talib.ATR(h,l,c,timeperiod=14)[-1]/base*10000,
         'talib_bb_position':(c[-1]-lower[-1])/(upper[-1]-lower[-1]) if upper[-1]>lower[-1] else None,'talib_stoch':stoch[-1]}
    return {k:float(v) if v is not None and math.isfinite(v) and INDICATORS[k][0]<=v<=INDICATORS[k][1] else None for k,v in out.items()}

def counts(db,now):
    day=datetime.fromtimestamp(now,timezone.utc).strftime('%Y-%m-%d')
    return tuple(db.execute(f"SELECT COUNT(*) FROM model_cloud_jobs WHERE strftime('{fmt}',at,'unixepoch')=?",(value,)).fetchone()[0] for fmt,value in (('%Y-%m-%d',day),('%Y-%m',day[:7])))

def reserve(db,key,now,c):
    d,m=counts(db,now)
    if (m+1)*CLOUD_JOB_ALLOWANCE_JPY>CLOUD_MONTHLY_BUDGET_JPY:return None,'Google Cloud budget reached'
    if d>=DAY_CAP or m>=MONTH_CAP:return None,'quota reached'
    if db.execute('SELECT 1 FROM model_cloud_jobs WHERE at>=? AND at<?',(int(now//3600)*3600,(int(now//3600)+1)*3600)).fetchone():return None,'hour already attempted'
    ident='fxii_'+hashlib.sha256(f'{int(now//3600)}:{c["project"]}'.encode()).hexdigest()[:32]
    db.execute('INSERT INTO model_cloud_jobs VALUES(?,?,?,?,?,?,?,NULL)',(ident,*key,now,c['project'],c['model'],'reserved'))
    return ident,'reserved'

def cloud(c,bars,job_id):
    from google.cloud import bigquery
    symbols=[];indices=[];prices=[]
    for s,(_,seq) in sorted(bars.items()):
        close=[float(x['c']) for x in seq[-CONTEXT:]]
        symbols.extend([s]*len(close));indices.extend(range(1,len(close)+1));prices.extend(close)
        # Alternate target in the same reserved job, no additional API call.
        from .day13_extended import return_series
        for lag,suffix in ((1,'__return'),(4,'__return4')):
            changes=return_series(seq[-(CONTEXT+lag):],lag)
            if len(changes)==CONTEXT:
                symbols.extend([s+suffix]*CONTEXT);indices.extend(range(1,CONTEXT+1));prices.extend(changes)
    if c['model'] not in MODELS:raise ValueError('Invalid model')
    sql=SQL.replace('@model',"'"+c['model']+"'")
    config=bigquery.QueryJobConfig(use_query_cache=False,maximum_bytes_billed=MAX_BYTES,job_timeout_ms=45000,
       labels={'component':'fxii-nextgen'},query_parameters=[bigquery.ArrayQueryParameter('symbols','STRING',symbols),bigquery.ArrayQueryParameter('indices','INT64',indices),bigquery.ArrayQueryParameter('prices','FLOAT64',prices)])
    client=bigquery.Client(project=c['project'],location=c['location'])
    try:
        job=client.query(sql,job_config=config,job_id=job_id,location=c['location'],retry=None,timeout=15,job_retry=None)
        try:rows=list(job.result(timeout=45,retry=None,job_retry=None))
        except Exception:
            try:job.cancel(retry=None,timeout=5)
            except Exception:pass
            raise
        return [dict(r) for r in rows],job.total_bytes_billed
    finally:client.close()

def parse(rows,bars,horizon=1):
    out={};seen=set()
    for r in rows:
        s=r.get('symbol')
        if s not in bars:continue
        try:
            if r['forecast_timestamp'].timestamp()!=(min(CONTEXT,len(bars[s][1]))+horizon)*3600:continue
            if s in seen:out.pop(s,None);continue
            seen.add(s)
            if r.get('ai_forecast_status')!='':continue
            pred,lo,hi=(float(r[k]) for k in ('forecast_value','prediction_interval_lower_bound','prediction_interval_upper_bound'))
            if not all(map(math.isfinite,(pred,lo,hi))) or not lo<=pred<=hi or pred<=0:continue
            if not -2000<=(pred/bars[s][1][-1]['c']-1)*10000<=2000:continue
            out[s]=(pred,lo,hi)
        except (KeyError,ValueError,TypeError,AttributeError,ArithmeticError):continue
    return out

def prepare(path,engine,primary,key,now):
    from .nextgen_research import connect,set_state
    bars=closed_bars(engine,primary,now)
    out={}
    for s,(origin,seq) in bars.items():
        try:out[s]={'origin':origin,**technical(seq)}
        except Exception:out[s]={'origin':origin}
    c=cfg(path);eligible={s:v for s,v in bars.items() if len(v[1])>=CONTEXT}
    status=c['status']
    if c['enabled']:
        status='waiting for fresh closed H1'
        if eligible:
            with connect(path) as db:
                db.execute('BEGIN IMMEDIATE')
                job,status=reserve(db,key,now,c)
            if job:
                try:
                    rows,billed=cloud(c,eligible,job)
                    parsed=[(h,s,v) for h in (1,4) for s,v in parse(rows,eligible,h).items()];issued=time.time()
                    # Convert one-step change forecast and interval to price units for common settlement.
                    for suffix,h,code in (('__return',1,-1),('__return4',4,-4)):
                        return_rows=[]
                        for raw in rows:
                            sym=raw.get('symbol','')
                            if not sym.endswith(suffix) or sym[:-len(suffix)] not in eligible:continue
                            name=sym[:-len(suffix)];base=eligible[name][1][-1]['c']
                            try:
                                converted=dict(raw,symbol=name)
                                for field in ('forecast_value','prediction_interval_lower_bound','prediction_interval_upper_bound'):
                                    converted[field]=base*(1+float(raw[field])/10000)
                                return_rows.append(converted)
                            except (ValueError,TypeError,KeyError):continue
                        parsed.extend((code,ss,v) for ss,v in parse(return_rows,eligible,h).items())
                    current=cfg(path)
                    with connect(path) as db:
                        accepted=0
                        for h,s,(pred,lo,hi) in parsed:
                            origin,seq=eligible[s]
                            if not 0<=issued-origin<=MAX_AGE or current!=c:continue
                            base=seq[-1]['c'];momentum=(base/seq[-2]['c']-1)*10000
                            accepted+=db.execute("INSERT OR IGNORE INTO model_forecasts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'pending',NULL)",
                                (*key,s,origin,c['model']+' / return'+(' / 4h' if h==-4 else '') if h<0 else c['model'] if h==1 else c['model']+' / 4h',issued,origin+abs(h)*3600,base,pred,lo,hi,momentum*abs(h))).rowcount
                        status='received' if accepted else 'no valid forecast'
                        db.execute('UPDATE model_cloud_jobs SET status=?,bytes_billed=? WHERE id=?',(status,billed,job))
                except Exception as exc:
                    status='cloud error: '+type(exc).__name__
                    with connect(path) as db:db.execute('UPDATE model_cloud_jobs SET status=? WHERE id=?',(status,job))
        with connect(path) as db:
            for s,(origin,_) in eligible.items():
                for h in (1,4):
                    label=c['model'] if h==1 else c['model']+' / 4h'
                    r=db.execute('SELECT * FROM model_forecasts WHERE account=? AND server=? AND symbol=? AND origin=? AND model=?',(*key,s,origin,label)).fetchone()
                    if r and cfg(path)==c and 0<=time.time()-origin<=MAX_AGE and r['issued']<=time.time():
                        feature=('timesfm' if c['model']==MODELS[0] else 'timesfm3')+('_bp' if h==1 else '_h4_bp')
                        out[s][feature]=(r['predicted']/r['base']-1)*10000
    with connect(path) as db:
        set_state(db,key,'model_status',dict(talib='ready' if any(any(v.get(k) is not None for k in INDICATORS if k.startswith('talib_')) for v in out.values()) else 'TA-Lib unavailable / waiting for H1',timesfm=status,at=time.time(),latest_indicators=out))
    return out

def settle(db,src,key,now):
    from .nextgen_research import quote
    for r in db.execute("SELECT * FROM model_forecasts WHERE account=? AND server=? AND status='pending' AND target+120<=?",(*key,now)).fetchall():
        q=quote(src,key,r['symbol'],r['target'],now)
        actual=(q['bid']+q['ask'])/2 if q else None
        db.execute('UPDATE model_forecasts SET status=?,actual=? WHERE account=? AND server=? AND symbol=? AND origin=? AND model=?',
                   ('closed' if actual is not None else 'missing',actual,*key,r['symbol'],r['origin'],r['model']))

def summary(db,key,path):
    from .nextgen_research import state
    import statistics
    c=cfg(path);d,m=counts(db,time.time());metrics=[]
    records=[dict(r) for r in db.execute('SELECT * FROM model_forecasts WHERE account=? AND server=? ORDER BY origin DESC',key)]
    for s,model in sorted({(r['symbol'],r['model']) for r in records}):
        group=[r for r in records if r['symbol']==s and r['model']==model]
        valid=[r for r in group if r['status']=='closed']
        vals=[((r['predicted']/r['base']-1)*10000,(r['actual']/r['base']-1)*10000,r) for r in valid]
        from .day13_research import forecast_gate
        metrics.append(dict(gate=forecast_gate([(x,y) for x,y,r in vals]),symbol=s,model=model,horizon_hours=(group[0]['target']-group[0]['origin'])//3600,n=len(vals),missing=sum(r['status']=='missing' for r in group),pending=sum(r['status']=='pending' for r in group),
            mae=statistics.mean(abs(x-y) for x,y,r in vals) if vals else None,
            zero_mae=statistics.mean(abs(y) for x,y,r in vals) if vals else None,
            momentum_mae=statistics.mean(abs(r['momentum']-y) for x,y,r in vals) if vals else None,
            direction_hit=sum(x*y>0 for x,y,r in vals)/len(vals) if vals else None,
            coverage=sum(r['lo']<=r['actual']<=r['hi'] for x,y,r in vals)/len(vals) if vals else None))
    from .day13_extended import forecast_comparison
    return dict(forecast_validation=forecast_comparison(records),enabled=c['enabled'],model=c['model'],config_status=c['status'],cloud_budget_jpy=CLOUD_MONTHLY_BUDGET_JPY,cloud_reserved_jpy=m*CLOUD_JOB_ALLOWANCE_JPY,cloud_remaining_jpy=max(0,CLOUD_MONTHLY_BUDGET_JPY-m*CLOUD_JOB_ALLOWANCE_JPY),cloud_actual_jpy=None,day_jobs=d,month_jobs=m,day_cap=DAY_CAP,month_cap=MONTH_CAP,max_bytes=MAX_BYTES,status=state(db,key,'model_status',{}),metrics=metrics,recent=records[:40])

def main():
    from .config import home
    p=argparse.ArgumentParser(description='Configure research-only BigQuery forecasting; charges may apply')
    p.add_argument('--project',help='Deprecated: if supplied, must match '+PROJECT_ENV+'; never overrides it');p.add_argument('--location',default='US');p.add_argument('--model',choices=MODELS,default=MODELS[0]);p.add_argument('--enable',action='store_true')
    a=p.parse_args()
    if a.project is not None and a.project!=project_id():p.error('--project must match '+PROJECT_ENV)
    try:configure(home()/'nextgen-research.sqlite3',a.location,a.model,a.enable)
    except ValueError as exc:p.error(str(exc))
    print('TimesFM '+('enabled' if a.enable else 'disabled')+' (research only)')

if __name__=='__main__':main()

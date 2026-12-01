"""Prospective operator-approved H1 input; no network or historical availability claims."""
import math,time,re,json,os
from pathlib import Path
from datetime import datetime
from .official_swap import JST
SERIES=('DXY','US2Y','US10Y','JP10Y','AU10Y','MX10Y','VIX','SP500','NASDAQ100','NIKKEI225','WTI','COPPER','IRONORE','CHINA_INDEX','USDMXN')
HORIZONS=(1,4,24,168)
WINDOW=300

def register(store,body,now=None):
    now=time.time() if now is None else now
    if not isinstance(body,dict) or set(body)!= {'series','close_utc','source','value','permission_confirmed'} or body['permission_confirmed'] is not True:raise ValueError('Explicit data permission confirmation required')
    s,source,v=body['series'],body['source'],body['value']
    if s not in SERIES or not isinstance(source,str) or not 1<=len(source.strip())<=120 or not isinstance(body['close_utc'],str):raise ValueError('Invalid series or source')
    if type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=1e9:raise ValueError('Positive finite observation required')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:00:00Z',body['close_utc']):raise ValueError('Exact UTC hourly close required')
    t=int(datetime.fromisoformat(body['close_utc'].replace('Z','+00:00')).timestamp())
    if not 0<=now-t<=WINDOW:raise ValueError('Observation must arrive within five minutes of close')
    source=source.strip()
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT source FROM strategy_external WHERE series=? LIMIT 1',(s,)).fetchone()
        if old and old['source']!=source:raise ValueError('Series source cannot change in this research ledger')
        row=db.execute('SELECT value FROM strategy_external WHERE series=? AND close_utc=?',(s,t)).fetchone()
        if row and row['value']!=v:raise ValueError('Immutable observation conflict')
        db.execute('INSERT OR IGNORE INTO strategy_external VALUES(?,?,?,?,?)',(s,t,now,source,v))
    return dict(series=s,close_utc=t,execution_enabled=False)

def ingest_local(store,now):
    """Optional local provider-produced JSON snapshot, never requests a data service."""
    raw=os.environ.get('FXII_EXTERNAL_INDEX_FILE','')
    if os.environ.get('FXII_EXTERNAL_INDEX_PERMISSION')!='1' or not raw:
        return dict(status='disabled',accepted=0,rejected=0)
    try:
        path=Path(raw)
        if not path.is_absolute() or raw.startswith(('\\\\','//')):raise ValueError('Local absolute file path required')
        with path.open('rb') as fh:data=fh.read(65537)
        if len(data)>65536:raise ValueError('Snapshot too large')
        values=json.loads(data)
        if not isinstance(values,list) or not 1<=len(values)<=len(SERIES):raise ValueError('Invalid snapshot list')
    except (OSError,ValueError,TypeError):
        return dict(status='unavailable_or_invalid',accepted=0,rejected=0)
    accepted=rejected=0
    for value in values:
        try:register(store,value,now);accepted+=1
        except (ValueError,TypeError,KeyError,ArithmeticError):rejected+=1
    return dict(status='local_snapshot',accepted=accepted,rejected=rejected)

def cycle(db,key,closes,now,forecast):
    # A verified clock sample, not today's offset applied to historical bars.
    for s,(t,_,v) in closes.items():
        if t%3600==0 and 0<=now-t<=WINDOW:
            db.execute('INSERT OR IGNORE INTO strategy_aligned VALUES(?,?,?,?,?,?)',(*key,s,t,now,v))
    data={}
    for row in db.execute('SELECT symbol,close_utc,value FROM strategy_aligned WHERE account=? AND server=? AND close_utc>=? AND observed<=?',(*key,now-120*86400,now)):
        data.setdefault(row['symbol'],{})[row['close_utc']]=row['value']
    ext={}
    for row in db.execute('SELECT series,close_utc,value FROM strategy_external WHERE close_utc>=? AND observed<=?',(now-120*86400,now)):
        ext.setdefault(row['series'],{})[row['close_utc']]=row['value']
    for row in db.execute("SELECT * FROM strategy_external_forecasts WHERE account=? AND server=? AND status='pending'",key).fetchall():
        due=row['bar']+row['horizon']*3600
        values=data.get(row['symbol'],{})
        if due in values:
            actual=math.log(values[due]/row['base_price'])*10000
            db.execute("UPDATE strategy_external_forecasts SET actual=?,observed=?,status='observed' WHERE account=? AND server=? AND symbol=? AND bar=? AND horizon=? AND family=?",(actual,now,*key,row['symbol'],row['bar'],row['horizon'],row['family']))
        elif now>due+7200:
            db.execute("UPDATE strategy_external_forecasts SET observed=?,status='missing' WHERE account=? AND server=? AND symbol=? AND bar=? AND horizon=? AND family=?",(now,*key,row['symbol'],row['bar'],row['horizon'],row['family']))
    out=[]
    for s,(t,_,v) in closes.items():
        values=data.get(s,{})
        if not values or max(values)!=t or not 0<=now-t<=WINDOW:continue
        for family,other in (('PROSPECTIVE_FX_UTC',{k:v for k,v in data.items() if k!=s}),('EXTERNAL_UTC',ext)):
            if not other:continue
            for h in HORIZONS:
                m=dict(forecast(s,{s:values,**other},h),family=family,close_utc=t)
                out.append(m)
                if 'predicted_bp' in m:
                    db.execute('INSERT OR IGNORE INTO strategy_external_forecasts(account,server,symbol,bar,horizon,family,issued,base_price,predicted,detail) VALUES(?,?,?,?,?,?,?,?,?,?)',(*key,s,t,h,family,now,v,m['predicted_bp'],json.dumps(m,allow_nan=False)))
    return out

def summary(db,key):
    return dict(samples=db.execute('SELECT COUNT(*) FROM strategy_external').fetchone()[0],
                aligned=db.execute('SELECT COUNT(*) FROM strategy_aligned WHERE account=? AND server=?',key).fetchone()[0],
                evaluated=db.execute("SELECT COUNT(*) FROM strategy_external_forecasts WHERE account=? AND server=? AND status='observed'",key).fetchone()[0])

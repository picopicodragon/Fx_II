"""Optional standalone Twelve Data hourly collector.

Disabled unless explicit permission and credentials are supplied. Writes only a
local research snapshot; never imports order transport or invokes AI. No daemon.
"""
import argparse,json,math,os,re,time,urllib.request,sqlite3
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from .strategy_external import SERIES,WINDOW

URL='https://api.twelvedata.com/time_series'
MAX_SERIES=4

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Redirect refused')

def configuration(env):
    if env.get('FXII_EXTERNAL_INDEX_PERMISSION')!='1' or env.get('FXII_TWELVE_DATA_PERMISSION')!='1':
        return None
    key=env.get('TWELVE_DATA_API_KEY','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,128}',key) or key.lower()=='demo':raise ValueError('Personal provider API key required')
    raw=env.get('FXII_EXTERNAL_INDEX_FILE','')
    path=Path(raw)
    if not raw or not path.is_absolute() or raw.startswith(('\\\\','//')) or path.suffix.lower()!='.json' or not path.parent.is_dir():raise ValueError('Existing local snapshot directory required')
    mapping=json.loads(env.get('FXII_TWELVE_DATA_MAP','{}'))
    if not isinstance(mapping,dict) or not 1<=len(mapping)<=MAX_SERIES:raise ValueError('Configure 1-4 permitted series')
    for s,v in mapping.items():
        if s not in SERIES or not isinstance(v,dict) or set(v)!= {'symbol','exchange','full_hour_confirmed'} or v['full_hour_confirmed'] is not True:raise ValueError('Explicit full-hour instrument mapping required')
        if not isinstance(v['symbol'],str) or not re.fullmatch(r'[A-Za-z0-9_./:-]{1,40}',v['symbol']):raise ValueError('Invalid instrument symbol')
        if not isinstance(v['exchange'],str) or not re.fullmatch(r'[A-Za-z0-9 _.-]{0,40}',v['exchange']):raise ValueError('Invalid exchange')
        if s!='USDMXN' and not v['exchange']:raise ValueError('Exchange identity required for non-FX series')
        if s=='USDMXN' and v['symbol']!='USD/MXN':raise ValueError('USD/MXN mapping mismatch')
    return key,path,mapping

def parse_bar(series,config,response,close):
    if response.get('status')!='ok':raise ValueError('Provider returned no usable data')
    meta=response['meta']
    if meta.get('symbol')!=config['symbol'] or meta.get('interval')!='1h':raise ValueError('Provider instrument or interval mismatch')
    if config['exchange'] and meta.get('exchange')!=config['exchange']:raise ValueError('Provider exchange mismatch')
    # Twelve Data intraday datetime identifies bar OPEN, requested in UTC.
    origin=datetime.fromtimestamp(close-3600,timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    bars=[x for x in response['values'] if x.get('datetime')==origin]
    if len(bars)!=1:raise ValueError('Immediately preceding full-hour bar unavailable')
    x=bars[0]
    o,h,l,c=(float(x[k]) for k in ('open','high','low','close'))
    if not all(math.isfinite(v) and 0<v<=1e9 for v in (o,h,l,c)) or l>min(o,c) or h<max(o,c):raise ValueError('Invalid OHLC')
    return dict(series=series,source='TwelveData:'+config['symbol']+(':'+config['exchange'] if config['exchange'] else ''),
                close_utc=datetime.fromtimestamp(close,timezone.utc).strftime('%Y-%m-%dT%H:00:00Z'),value=c,permission_confirmed=True)

def fetch(config,key):
    args=dict(symbol=config['symbol'],interval='1h',outputsize=3,timezone='UTC')
    if config['exchange']:args['exchange']=config['exchange']
    req=urllib.request.Request(URL+'?'+urlencode(args),headers={'Authorization':'apikey '+key,'Accept':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=6) as res:
        raw=res.read(65537)
    if len(raw)>65536:raise ValueError('Oversized provider response')
    return json.loads(raw)

def collect(env=None,clock=time.time,fetcher=fetch):
    env=os.environ if env is None else env
    cfg=configuration(env)
    if cfg is None:return dict(status='PERMISSION_REQUIRED',network_requested=False,accepted=0)
    key,path,mapping=cfg
    now=clock();close=int(now//3600)*3600
    # Wait a short period for the just-completed bar to be published, but
    # leave time for the consumer to observe it within its original window.
    if not 60<=now-close<=WINDOW-45:return dict(status='OUTSIDE_COLLECTION_WINDOW',network_requested=False,accepted=0)
    # Atomic cross-process reservation; no retry after an attempted UTC hour.
    # The maximum recorded hour also prevents a backward clock from replaying it.
    ledger=path.with_name(path.name+'.collector.sqlite3')
    with closing(sqlite3.connect(ledger,timeout=3)) as db:
        db.execute('CREATE TABLE IF NOT EXISTS attempt (id INTEGER PRIMARY KEY CHECK(id=1),hour INTEGER NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT hour FROM attempt WHERE id=1').fetchone()
        if previous and previous[0]>=close:return dict(status='ALREADY_ATTEMPTED',network_requested=False,accepted=0)
        db.execute('INSERT INTO attempt VALUES(1,?) ON CONFLICT(id) DO UPDATE SET hour=excluded.hour',(close,))
        db.commit()
    accepted=[];failures={};calls=0
    for series,config in mapping.items():
        if clock()-close>WINDOW-20:break
        try:
            calls+=1
            record=parse_bar(series,config,fetcher(config,key),close)
            if not 0<=clock()-close<=WINDOW-20:raise ValueError('Late response')
            accepted.append(record)
        except Exception as ex:
            # Never log provider body, URL, key or arbitrary exception text.
            failures[series]=type(ex).__name__
    if accepted and clock()-close<=WINDOW-15:
        temp=None
        try:
            with NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,prefix='.fxii_index_',delete=False) as fh:
                temp=Path(fh.name);json.dump(accepted,fh,allow_nan=False)
            temp.replace(path)
        finally:
            if temp and temp.exists():temp.unlink()
        return dict(status='SNAPSHOT_WRITTEN',network_requested=bool(calls),calls=calls,accepted=len(accepted),failures=failures)
    return dict(status='NO_FRESH_OBSERVATIONS',network_requested=bool(calls),calls=calls,accepted=0,failures=failures)

def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:out=collect()
    except (ValueError,TypeError,KeyError,OSError,ArithmeticError,sqlite3.Error) as ex:
        out=dict(status='CONFIGURATION_OR_IO_ERROR',error_type=type(ex).__name__,accepted=0)
    print(json.dumps(out,allow_nan=False))
    return 0 if out['status']=='SNAPSHOT_WRITTEN' else 2

if __name__=='__main__':raise SystemExit(main())

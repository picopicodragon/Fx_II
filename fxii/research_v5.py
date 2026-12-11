"""Independent research archive. No broker execution or synthetic forward evidence."""
import json
import math
import sqlite3
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

FRAMES={'M1':60,'M5':300,'M15':900,'H1':3600,'H4':14400,'D1':86400}
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
SCHEMA="""
CREATE TABLE IF NOT EXISTS clock_evidence(source TEXT,symbol TEXT,at REAL,offset INTEGER,status TEXT,PRIMARY KEY(source,symbol,at));
CREATE TABLE IF NOT EXISTS bars(source TEXT,symbol TEXT,frame TEXT,broker_time INTEGER,
 o REAL,h REAL,l REAL,c REAL,v INTEGER,received REAL,origin TEXT,
 PRIMARY KEY(source,symbol,frame,broker_time));
CREATE TABLE IF NOT EXISTS feed_status(source TEXT,symbol TEXT,frame TEXT,at REAL,status TEXT,
 PRIMARY KEY(source,symbol,frame));
CREATE TABLE IF NOT EXISTS feed_events(source TEXT,symbol TEXT,frame TEXT,at REAL,status TEXT,previous TEXT);
CREATE TABLE IF NOT EXISTS observations(source TEXT,symbol TEXT,hour INTEGER,at REAL,features TEXT,
 PRIMARY KEY(source,symbol,hour));
CREATE TABLE IF NOT EXISTS quote_archive(source TEXT,symbol TEXT,at REAL,bid REAL,ask REAL,
 PRIMARY KEY(source,symbol,at));
CREATE TABLE IF NOT EXISTS forecast_archive(source TEXT,symbol TEXT,origin INTEGER,model TEXT,issued REAL,target INTEGER,base REAL,predicted REAL,lo REAL,hi REAL,
 PRIMARY KEY(source,symbol,origin,model,issued));
CREATE TABLE IF NOT EXISTS hypothesis_archive(source TEXT,id TEXT,created REAL,strategy TEXT,feature TEXT,op TEXT,threshold REAL,side TEXT,horizon INTEGER,
 PRIMARY KEY(source,id));
"""
def connect(root):
    db=sqlite3.connect(Path(root)/'market-research.sqlite3',timeout=5)
    db.row_factory=sqlite3.Row
    db.executescript(SCHEMA)
    return db

def record_feed(db,source,symbol,frame,now,status):
    prev=db.execute('SELECT status FROM feed_status WHERE source=? AND symbol=? AND frame=?',(source,symbol,frame)).fetchone()
    if not prev or prev[0]!=status:
        db.execute('INSERT INTO feed_events VALUES(?,?,?,?,?,?)',(source,symbol,frame,now,status,prev[0] if prev else None))
    db.execute('INSERT OR REPLACE INTO feed_status VALUES(?,?,?,?,?)',(source,symbol,frame,now,status))
    db.execute('DELETE FROM feed_events WHERE at<?',(now-30*86400,))

def ingest_bars(db,source,symbol,frame,rows,now):
    if source!='RakutenSecurities-Demo' or symbol not in SYMBOLS or frame not in FRAMES:
        raise ValueError('Unsupported source')
    valid=[]
    for r in rows:
        t,o,h,l,c,v=(r[k] for k in ('t','o','h','l','c','v'))
        if not all(type(x) in (int,float) and math.isfinite(x) for x in (t,o,h,l,c,v)) or int(t)!=t or not 0<t<=now+10800 or not 0<l<=min(o,c)<=max(o,c)<=h or v<0 or int(v)!=v:
            raise ValueError('Invalid bar')
        valid.append((source,symbol,frame,int(t),o,h,l,c,int(v),now,'BACKFILL'))
    db.executemany('INSERT OR IGNORE INTO bars VALUES(?,?,?,?,?,?,?,?,?,?,?)',valid)
    record_feed(db,source,symbol,frame,now,'received' if valid else 'empty')

def collect(root,engine,primary,now):
    with closing(connect(root)) as db,db:
        for symbol,bridge in engine.bridges().items():
            if symbol not in SYMBOLS:continue
            try:
                q=bridge.snapshot()
                if q['account']!=primary['account'] or q['server']!=primary['server'] or q['symbol']!=symbol or not 0<=q['age_seconds']<=35 or not 0<=q['quote_age_seconds']<=120:continue
                from .day13_extended import clock_evidence
                offset=bridge.clock_offset(primary['account']) if hasattr(bridge,'clock_offset') else None
                db.execute('INSERT OR IGNORE INTO clock_evidence VALUES(?,?,?,?,?)',(q['server'],symbol,now,offset,clock_evidence(q.get('epoch',0),now,offset)))
                for frame in FRAMES:
                    try:
                        path=bridge.path/('bars_research_'+frame+'.csv')
                        if path.exists() and time.time()-path.stat().st_mtime>1200:
                            record_feed(db,q['server'],symbol,frame,now,'stale')
                            continue
                        ingest_bars(db,q['server'],symbol,frame,(bridge.bars('research_'+frame) or (bridge.bars(frame) if frame != 'M1' else [])),now)
                    except (ValueError,OSError,KeyError,TypeError):
                        record_feed(db,q['server'],symbol,frame,now,'invalid/unavailable')
            except (ValueError,OSError,KeyError,TypeError):continue

def migrate_samples(root,db,src=None):
    """Preserve first point-in-time feature set; account-specific results remain separate."""
    with closing(connect(root)) as dest,dest:
        dest.executemany('INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?)',
          (tuple(r) for r in db.execute("SELECT server,symbol,hour,at,features FROM samples WHERE server='RakutenSecurities-Demo' ORDER BY at,account")))
        dest.executemany('INSERT OR IGNORE INTO forecast_archive VALUES(?,?,?,?,?,?,?,?,?,?)',
          (tuple(r) for r in db.execute("SELECT server,symbol,origin,model,issued,target,base,predicted,lo,hi FROM model_forecasts WHERE server='RakutenSecurities-Demo' ORDER BY issued,account")))
        # Exclude data-restricted hypotheses; no historical permission or outcomes copied.
        dest.executemany('INSERT OR IGNORE INTO hypothesis_archive VALUES(?,?,?,?,?,?,?,?,?)',
          (tuple(r) for r in db.execute("SELECT server,id,created,strategy,feature,op,threshold,side,horizon FROM rules WHERE server='RakutenSecurities-Demo' AND feature NOT LIKE 'pm_%' ORDER BY created,account")))
        if src is not None:
            dest.executemany('INSERT OR IGNORE INTO quote_archive VALUES(?,?,?,?,?)',
              (tuple(r) for r in src.execute("SELECT server,symbol,at,bid,ask FROM ai_quality_quotes WHERE server='RakutenSecurities-Demo' AND bid>0 AND ask>=bid ORDER BY at,account")))


def regime(f):
    adx=f.get('adx');trend=f.get('trend');atr=f.get('talib_atr_bp')
    direction='unknown' if adx is None or trend is None else 'range' if adx<20 else 'up' if trend>0 else 'down' if trend<0 else 'mixed'
    volatility='unknown' if atr is None else 'high' if atr>=20 else 'low' if atr<=5 else 'normal'
    return direction,volatility

def directions(f):
    a,b=f.get('technical'),f.get('fundamental')
    if a not in (-1,0,1) or b not in (-1,0,1):return {}
    def sign(x):return 1 if x>0 else -1 if x<0 else 0
    z=f.get('timesfm_bp');trend=f.get('trend')
    return {'agreement':a if a==b else 0,'technical':a,'fundamental':b,
            'timesfm':sign(z) if z is not None else None,
            'regime':a if regime(f)[0] in ('up','down') else b,
            'rule_only':trend,'abstain_on_conflict':0 if a!=b else a}

def stats(values):
    n=len(values)
    if not n:return dict(n=0,mean_bp=None,win=None,profit_factor=None,drawdown_bp=None)
    pos=sum(max(0,x) for x in values);neg=-sum(min(0,x) for x in values)
    peak=equity=dd=0
    for x in values:
        equity+=x;peak=max(peak,equity);dd=max(dd,peak-equity)
    return dict(n=n,mean_bp=sum(values)/n,win=sum(x>0 for x in values)/n,profit_factor=pos/neg if neg else None,drawdown_bp=dd)

def compare(db,key):
    groups=defaultdict(list);alternatives=defaultdict(list)
    for r in db.execute("""SELECT t.symbol,t.net_bp,t.at,r.strategy,s.features FROM trials t
       JOIN rules r ON r.account=t.account AND r.server=t.server AND r.id=t.rule
       JOIN samples s ON s.account=t.account AND s.server=t.server AND s.symbol=t.symbol AND s.at=t.at
       WHERE t.account=? AND t.server=? AND t.status='closed' AND r.feature='baseline' ORDER BY t.at""",key):
        f=json.loads(r['features']);groups[(r['strategy'],r['symbol'],*regime(f))].append(r['net_bp'])
    for r in db.execute("""SELECT s.symbol,s.features,o.buy_bp,o.sell_bp FROM samples s JOIN outcomes o
       USING(account,server,symbol,hour) WHERE s.account=? AND s.server=? AND o.status='closed' ORDER BY s.at""",key):
        f=json.loads(r['features']);d=directions(f)
        if not d or f['technical']==f['fundamental']:continue
        if any(v is None for v in d.values()):continue
        for k,v in d.items():
            if v is not None:alternatives[(r['symbol'],k)].append(r['buy_bp'] if v==1 else r['sell_bp'] if v==-1 else 0)
    return dict(regimes=[dict(strategy=k[0],symbol=k[1],trend=k[2],volatility=k[3],**stats(v)) for k,v in sorted(groups.items())],
      disagreement=[dict(symbol=k[0],method=k[1],**stats(v)) for k,v in sorted(alternatives.items())],
      scope='exploratory only; baseline results and 1h matched opportunities; no promotion')

def report(root,db,key):
    p=Path(root)/'market-research.sqlite3'
    quality=[];count=0;historical=[];archive_counts={};feed_events=[]
    if p.exists():
        with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as a:
            a.row_factory=sqlite3.Row
            count=a.execute('SELECT COUNT(*) FROM observations').fetchone()[0]
            archive_counts={table:a.execute('SELECT COUNT(*) FROM '+table).fetchone()[0] for table in ('quote_archive','forecast_archive','hypothesis_archive') if a.execute('SELECT 1 FROM sqlite_master WHERE name=?',(table,)).fetchone()}
            for r in a.execute('SELECT symbol,frame,COUNT(*) n,MIN(broker_time) earliest,MAX(broker_time) latest,MAX(received) received FROM bars GROUP BY symbol,frame'):
                item=dict(r)
                stamps=[v[0] for v in a.execute('SELECT broker_time FROM bars WHERE symbol=? AND frame=? ORDER BY broker_time',(r['symbol'],r['frame']))]
                step=FRAMES[r['frame']]
                item['gap_intervals']=sum(y-x>step for x,y in zip(stamps,stamps[1:]))
                item['unobserved_slots_including_closures']=sum(max(0,(y-x)//step-1) for x,y in zip(stamps,stamps[1:]))
                quality.append(item)
            statuses=[dict(r) for r in a.execute('SELECT * FROM feed_status')]
            if a.execute("SELECT 1 FROM sqlite_master WHERE name='feed_events'").fetchone():feed_events=[dict(r) for r in a.execute('SELECT * FROM feed_events ORDER BY at DESC LIMIT 100')]
            clocks=[dict(r) for r in a.execute("SELECT * FROM clock_evidence ORDER BY at DESC LIMIT 100")] if a.execute("SELECT 1 FROM sqlite_master WHERE name='clock_evidence'").fetchone() else []
            historical=historical_screen(a)
            from .research_completion import report as completion_report
            completion=completion_report(a,time.time())
    else:statuses=[];completion={};clocks=[]
    return dict(execution_enabled=False,market_observations=count,archive_counts=archive_counts,completion=completion,bars=quality,feed_status=statuses,feed_events=feed_events,clock_evidence=clocks,historical_screen=historical,**compare(db,key),
                timestamp_basis='raw broker timestamps; historical DST not inferred; never forward fills')

def exit_comparison(src,key,now):
    """Same entry and continuous sampled executable quote path, not tick-exact execution."""
    cols={r[1] for r in src.execute('PRAGMA table_info(strategy_trades)')}
    if not {'deadline','sl','tp','entry','opened','side','symbol'}<=cols:return []
    groups=defaultdict(list); paired=defaultdict(list)
    from .research_completion import exit_variants
    for r in src.execute('SELECT * FROM strategy_trades WHERE account=? AND server=? AND closed IS NOT NULL AND opened>=? ORDER BY opened LIMIT 200',(*key,now-90*86400)):
        if r['side'] not in ('BUY','SELL') or not r['entry'] or r['entry']<=0:continue
        start=r['opened'];entry=r['entry'];sign=1 if r['side']=='BUY' else -1
        for hours in (1,2,4,8,12,24,48,72):
            end=start+hours*3600
            if now<end+120:continue
            quotes=src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at BETWEEN ? AND ? ORDER BY at',(*key,r['symbol'],start,end+120)).fetchall()
            last=start;path=[];prices=[]
            for q in quotes:
                if q['at']-last>180 or not 0<q['bid']<=q['ask']:break
                last=q['at'];prices.append((last,q['bid'] if sign>0 else q['ask']));path.append(sign*((q['bid'] if sign>0 else q['ask'])-entry)/entry*10000)
                if last>=end:
                    groups[(r['symbol'],hours)].append((path[-1]-1,max(path),min(path)))
                    if hours==24 and r['sl'] and r['tp']:
                        for name,val in exit_variants(prices,entry,r['side'],r['sl'],r['tp']).items():paired[(r['symbol'],name)].append(val)
                    break
    return [dict(symbol=k[0],hours=k[1],**stats([x[0] for x in v]),mean_mfe_bp=sum(x[1] for x in v)/len(v),mean_mae_bp=sum(x[2] for x in v)/len(v),scope='fixed time, spread observed, 1bp friction, no swap; horizons have different coverage') for k,v in sorted(groups.items())]+[dict(symbol=k[0],method=k[1],hours=24,**stats(v),scope='matched 24h sampled path, price only') for k,v in sorted(paired.items())]

def historical_screen(db):
    """Predeclared H1 trend test, next bar open, never joins live trials."""
    results=[]
    for symbol in SYMBOLS:
        rows=list(db.execute("SELECT broker_time,o,c FROM bars WHERE source='RakutenSecurities-Demo' AND symbol=? AND frame='H1' ORDER BY broker_time",(symbol,)))
        values=[]
        for i in range(20,len(rows)-5):
            window=rows[i-20:i+6]
            if any(b['broker_time']-a['broker_time']!=3600 for a,b in zip(window,window[1:])):continue
            sign=1 if rows[i]['c']>sum(r['c'] for r in rows[i-19:i+1])/20 else -1
            entry=rows[i+1]['o'];exit=rows[i+5]['o']
            # Nonoverlapping entry buckets, conservative assumed cost, independent from live.
            if i%4==0:values.append((rows[i]['broker_time'],sign*(exit-entry)/entry*10000-3))
        cut=int(len(values)*.7)
        results.append(dict(symbol=symbol,training=stats([v for _,v in values[:cut]]),holdout=stats([v for _,v in values[cut:]]),assumed_cost_bp=3,scope='exploratory H1 SMA20; time ordered 70/30 split; raw broker time; no swap'))
    return results


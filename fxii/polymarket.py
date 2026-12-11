"""Zero-budget, local prediction-market research. No trading or wallet interfaces."""
import json
import math
import re
import sqlite3
import statistics
import time
from pathlib import Path
from contextlib import closing
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

BUDGET_JPY = 0
INTERVAL = 300
MAX_AGE = 900
SYMBOLS = ('USDJPY', 'MXNJPY', 'AUDJPY', 'AUDUSD')
STRATEGIES = ('A_TREND','B_LEAD','C_REVERSAL','D_CARRY','E_ROLLOVER','F_PULLBACK',
              'G_FUND','H_TECH','I_HORIZON','J_DIVERGENCE','K_PROPAGATION','L_ADAPTIVE')
SCHEMA = """
CREATE TABLE IF NOT EXISTS pm_observation(token TEXT,at REAL,source_at REAL,currency TEXT,direction INTEGER,
 question TEXT,prob REAL,spread REAL,volume REAL,liquidity REAL,expiry REAL, PRIMARY KEY(token,at));
CREATE INDEX IF NOT EXISTS pm_time ON pm_observation(at);
CREATE TABLE IF NOT EXISTS pm_meta(token TEXT PRIMARY KEY, condition_id TEXT, currency TEXT, direction INTEGER, category TEXT, first_seen REAL, expiry REAL);
CREATE TABLE IF NOT EXISTS pm_oi(token TEXT,at REAL,value REAL,PRIMARY KEY(token,at));
CREATE TABLE IF NOT EXISTS pm_history(token TEXT,at REAL,prob REAL,retrieved REAL,PRIMARY KEY(token,at));
CREATE TABLE IF NOT EXISTS pm_backfill(token TEXT PRIMARY KEY,at REAL,status TEXT);
CREATE TABLE IF NOT EXISTS pm_state(name TEXT PRIMARY KEY,value TEXT);
"""
RESEARCH_SCHEMA = """
CREATE TABLE IF NOT EXISTS pm_samples(account INTEGER,server TEXT,symbol TEXT,at REAL,score REAL,
 risk REAL,coverage INTEGER,PRIMARY KEY(account,server,symbol,at));
"""
# Conservative explicit policy-action questions; threshold/multi-outcome questions require review.
BANKS = {'USD':r'fed(?:eral reserve)?|fomc','JPY':r'boj|bank of japan',
         'AUD':r'rba|reserve bank of australia','MXN':r'banxico|bank of mexico'}

def config(root):
    try:
        p=Path(root)/'polymarket.json'
        if p.stat().st_size>65536:return {}
        x=json.loads(p.read_text(encoding='utf-8-sig'))
        return x if isinstance(x,dict) else {}
    except (OSError,ValueError):return {}

def enabled(root):
    c=config(root)
    return c.get('local_research') is True and (c.get('free_api_scope_confirmed') is True or c.get('public_research_opt_in') is True) and type(c.get('budget_jpy')) is int and c['budget_jpy']==0

def number(x):
    try:
        if isinstance(x,bool):return None
        v=float(x)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError,OverflowError):return None

def stamp(x):
    try:return datetime.fromisoformat(x.replace('Z','+00:00')).timestamp() if isinstance(x,str) and ('Z' in x or '+' in x[10:]) else None
    except (ValueError,OverflowError):return None

def classify(q):
    q=q.lower()
    currencies=[c for c,p in BANKS.items() if re.search(r'\b(?:'+p+r')\b',q)]
    if len(currencies)!=1 or re.search(r'\b(?:not|no|or|before|by|at least|exactly|more|less|above|below|bps|basis points)\b',q):return None
    up=bool(re.search(r'\b(?:raise|hike|increase)\b',q))
    down=bool(re.search(r'\b(?:cut|lower|reduce)\b',q))
    if up==down or not re.search(r'\b(?:rate|rates|interest)\b',q):return None
    return currencies[0],1 if up else -1

def macro_classify(q):
    policy=classify(q)
    if policy:return (*policy,'policy')
    q=q.lower()
    if re.search(r'\b(?:inflation|cpi|pce)\b',q):category='inflation'
    elif re.search(r'\b(?:unemployment|payrolls|jobs report)\b',q):category='employment'
    elif re.search(r'\b(?:ceasefire|invasion|military strike|war)\b',q):return 'GLOBAL',0,'geopolitics'
    else:return None
    currencies=[c for c,pattern in {'USD':r'us|u\.s\.|united states|fed','JPY':r'japan|japanese','AUD':r'australia|australian','MXN':r'mexico|mexican'}.items() if re.search(r'\b(?:'+pattern+r')\b',q)]
    return (currencies[0],0,category) if len(currencies)==1 else None

def array(x):
    return json.loads(x) if isinstance(x,str) else x

def normalize(m,now):
    try:
        q=m['question']; kind=macro_classify(q)
        exp=stamp(m.get('endDate')); updated=stamp(m.get('updatedAt'))
        if not kind or not m.get('active') or m.get('closed') or not exp or exp<=now or updated is None or not 0<=now-updated<=MAX_AGE:return None
        outcomes=array(m['outcomes']);tokens=array(m['clobTokenIds'])
        if outcomes!=['Yes','No'] or len(tokens)!=2 or not re.fullmatch(r'\d{1,80}',str(tokens[0])):return None
        vol=number(m.get('volume24hr'));liq=number(m.get('liquidityNum'))
        if vol is None or liq is None or vol<1000 or liq<1000:return None
        return dict(token=str(tokens[0]),currency=kind[0],direction=kind[1],question=q[:300],volume=vol,liquidity=liq,expiry=exp,category=kind[2],condition_id=str(m.get('conditionId','')))
    except (KeyError,TypeError,ValueError,AttributeError):return None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def get_json(host,path,params):
    if (host,path) not in {('gamma-api.polymarket.com','/markets'),('gamma-api.polymarket.com','/tags'),('gamma-api.polymarket.com','/events'),('clob.polymarket.com','/book'),('clob.polymarket.com','/prices-history'),('data-api.polymarket.com','/oi')}:
        raise ValueError('Unsupported public endpoint')
    url='https://'+host+path+'?'+urlencode(params)
    with build_opener(NoRedirect()).open(Request(url,headers={'User-Agent':'Fx-II-local-research/1.0','Accept':'application/json'}),timeout=8) as r:
        raw=r.read(4_000_001)
    if len(raw)>4_000_000:raise ValueError('response limit')
    return json.loads(raw)

def book(value,now):
    if not isinstance(value,dict):return None
    t=number(value.get('timestamp'))
    if t is None:return None
    if t>1e12:t/=1000
    if not 0<=now-t<=MAX_AGE:return None
    def prices(side):
        return [p for item in value.get(side,[]) if (p:=number(item.get('price'))) is not None and 0<p<1 and (number(item.get('size')) or 0)>0]
    bids,asks=prices('bids'),prices('asks')
    if not bids or not asks:return None
    b,a=max(bids),min(asks)
    if not 0<b<=a<1 or a-b>.08:return None
    return t,(a+b)/2,a-b

def collect(root,fetch=get_json,clock=time.time):
    root=Path(root)
    if not enabled(root):return 'permission unconfirmed'
    root.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(root/'polymarket.sqlite3',timeout=5)) as db:
        db.executescript(SCHEMA)
        now=clock()
        row=db.execute("SELECT value FROM pm_state WHERE name='retry_at'").fetchone()
        if row and now<float(row[0]):return 'backoff'
        def state(name,value):
            db.execute('INSERT OR REPLACE INTO pm_state VALUES(?,?)',(name,str(value)))
        with db:state('retry_at',now+INTERVAL);state('attempt',now)
        started=time.monotonic();slow=False
        original_fetch=fetch
        def measured_fetch(*args):
            nonlocal slow
            t=time.monotonic()
            try:return original_fetch(*args)
            finally:
                if time.monotonic()-t>=3:slow=True
        fetch=measured_fetch
        try:
            markets=[]
            for offset in range(0,1000,100):
                rows=fetch('gamma-api.polymarket.com','/markets',dict(active='true',closed='false',limit=100,offset=offset,order='volume24hr',ascending='false'))
                if not isinstance(rows,list):raise ValueError('market schema')
                markets.extend(x for m in rows if (x:=normalize(m,clock())))
                if len(rows)<100:break
            selected=[]
            for currency in (*BANKS,'GLOBAL'):
                selected.extend(sorted((m for m in markets if m['currency']==currency and m['category']=='policy'),key=lambda m:(m['expiry'],-m['volume']))[:4])
                selected.extend(sorted((m for m in markets if m['currency']==currency and m['category']!='policy'),key=lambda m:-m['volume'])[:2])
            def optional(host,path,params):
                try:return fetch(host,path,params)
                except HTTPError as e:
                    if e.code in (401,403,429,451):raise
                    state(path+'_error',str(e.code));return None
                except (ValueError,OSError) as e:
                    state(path+'_error',type(e).__name__);return None
            # Discover relevant tag IDs instead of assuming fixed provider IDs.
            tags=optional('gamma-api.polymarket.com','/tags',{'limit':100})
            targeted=[]
            if isinstance(tags,list):
                for tag in tags:
                    label=str(tag.get('label','')) if isinstance(tag,dict) else ''
                    if not re.search(r'econom|finance|fed|fomc|inflation|interest rate|monetary policy|japan|boj|australia|rba|mexico|banxico|central bank',label,re.I):continue
                    ident=str(tag.get('id',''))
                    if not ident.isdigit():continue
                    targeted.append(ident)
                    if len(targeted)>=8:break
            extra=[]
            for ident in targeted:
                events=optional('gamma-api.polymarket.com','/events',dict(tag_id=ident,active='true',closed='false',limit=50))
                if not isinstance(events,list):continue
                for event in events:
                    for raw in event.get('markets',[]) if isinstance(event,dict) else []:
                        if (m:=normalize(raw,clock())):extra.append(m)
            markets=list({m['token']:m for m in markets+extra}.values())
            selected=[]
            for currency in (*BANKS,'GLOBAL'):
                selected.extend(sorted((m for m in markets if m['currency']==currency and m['category']=='policy'),key=lambda m:(m['expiry'],-m['volume']))[:4])
                selected.extend(sorted((m for m in markets if m['currency']==currency and m['category']!='policy'),key=lambda m:-m['volume'])[:2])
            state('targeted_tags',len(targeted));state('targeted_markets',len(extra))
            state('selected_policy_coverage',json.dumps({c:sum(m['currency']==c and m['category']=='policy' for m in selected) for c in BANKS}))
            observations=[]; metadata=[]; oi=[]; history=[]; backfills=[]
            for m in {m['token']:m for m in selected}.values():
                if not enabled(root):return 'permission disabled'
                metadata.append((m['token'],m['condition_id'],m['currency'],m['direction'],m['category'],now,m['expiry']))
                b=book(optional('clob.polymarket.com','/book',{'token_id':m['token']}),clock())
                if b:
                    t,p,s=b; observations.append((m['token'],clock(),t,m['currency'],m['direction'],m['question'],p,s,m['volume'],m['liquidity'],m['expiry']))
                if re.fullmatch(r'0x[0-9a-fA-F]{64}',m['condition_id']):
                    values=optional('data-api.polymarket.com','/oi',{'market':m['condition_id']})
                    if isinstance(values,list):
                        for v in values:
                            if isinstance(v,dict) and str(v.get('market','')).lower()==m['condition_id'].lower() and (n:=number(v.get('value'))) is not None and n>=0:
                                oi.append((m['token'],clock(),n));break
                if not slow and time.monotonic()-started<30 and len(backfills)<2 and not db.execute("SELECT 1 FROM pm_backfill WHERE token=? AND at>?",(m['token'],now-86400)).fetchone():
                    response=optional('clob.polymarket.com','/prices-history',{'market':m['token'],'interval':'max','fidelity':60})
                    points=history_points(response,now,m['expiry'])
                    history.extend((m['token'],t,p,clock()) for t,p in points)
                    backfills.append((m['token'],clock(),'received' if points else 'empty'))
            with db:
                db.executemany('INSERT OR IGNORE INTO pm_meta VALUES(?,?,?,?,?,?,?)',metadata)
                db.executemany('INSERT OR IGNORE INTO pm_oi VALUES(?,?,?)',oi)
                db.executemany('INSERT OR IGNORE INTO pm_history VALUES(?,?,?,?)',history)
                db.executemany('INSERT OR REPLACE INTO pm_backfill VALUES(?,?,?)',backfills)
                db.executemany('INSERT OR IGNORE INTO pm_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)',observations)
                state('status','received' if observations else 'no qualified markets');state('success',clock())
                state('network_slow',int(slow));state('cycle_seconds',round(time.monotonic()-started,2));state('retry_at',clock()+(900 if slow else INTERVAL))
                state('coverage',json.dumps({c:sum(m['currency']==c for m in markets) for c in (*BANKS,'GLOBAL')}))
            return 'received' if observations else 'no qualified markets'
        except Exception as e:
            code=e.code if isinstance(e,HTTPError) else None
            with db:
                state('status','HTTP '+str(code) if code else type(e).__name__)
                state('retry_at',clock()+(86400 if code in (401,403,451) else 1800 if code==429 else 300))
            return 'failed'

def history_points(response,now,expiry):
    if not isinstance(response,dict) or not isinstance(response.get('history'),list):return []
    out={}
    for item in response['history']:
        if not isinstance(item,dict):continue
        t,p=number(item.get('t')),number(item.get('p'))
        if t is not None and p is not None and 0<t<=min(now,expiry) and 0<=p<=1:out[t]=p
    return sorted(out.items())

def snapshot(root,now):
    result=dict(budget_jpy=0,spent_jpy=0,enabled=enabled(root),execution_enabled=False,
                external_ai_enabled=enabled(root) and config(root).get('free_api_scope_confirmed') is True and config(root).get('derived_ai_scope_confirmed') is True,status='permission unconfirmed',markets=[],pairs={})
    if not result['enabled']:return result
    try:
        with closing(sqlite3.connect((Path(root)/'polymarket.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            st=dict(db.execute('SELECT name,value FROM pm_state'))
            result.update(status=st.get('status','waiting'),last_success=number(st.get('success')),market_coverage=json.loads(st.get('coverage','{}')),targeted_tags=number(st.get('targeted_tags')),targeted_markets=number(st.get('targeted_markets')))
            result['selected_policy_coverage']=json.loads(st.get('selected_policy_coverage','{}'))
            result['oi_status']={'received_rows':db.execute('SELECT COUNT(*) FROM pm_oi').fetchone()[0],'last_error':st.get('/oi_error'),'coverage_unknown':True}
            rows=db.execute('SELECT * FROM pm_observation WHERE at BETWEEN ? AND ? AND source_at BETWEEN ? AND ? AND expiry>? ORDER BY at DESC',(now-MAX_AGE,now,now-MAX_AGE,now,now)).fetchall()
            latest={}
            for r in rows:latest.setdefault(r['token'],dict(r))
            scores={c:[] for c in BANKS}
            for r in latest.values():
                meta=db.execute('SELECT category FROM pm_meta WHERE token=?',(r['token'],)).fetchone()
                r['category']=meta[0] if meta else 'policy'
                oi=db.execute('SELECT at,value FROM pm_oi WHERE token=? AND at BETWEEN ? AND ? ORDER BY at DESC LIMIT 1',(r['token'],now-MAX_AGE,now)).fetchone()
                r['oi']=oi[1] if oi else None
                r['oi_at']=oi[0] if oi else None
                for label,seconds in [('5m',300),('1h',3600),('4h',14400),('24h',86400)]:
                    target=r['at']-seconds
                    old=db.execute('SELECT prob FROM pm_observation WHERE token=? AND at BETWEEN ? AND ? AND source_at<=? ORDER BY at DESC LIMIT 1',(r['token'],target-min(seconds,900),target,target)).fetchone()
                    r['change_'+label]=None if not old else round((r['prob']-old[0])*100,3)
                if r['currency'] in scores and r['direction'] and r['change_1h'] is not None:scores[r['currency']].append(r['direction']*r['change_1h'])
            result['history_points']=db.execute('SELECT count(*) FROM pm_history').fetchone()[0]
            result['backfilled_markets']=db.execute("SELECT count(*) FROM pm_backfill WHERE status='received'").fetchone()[0]
            result['oi_status'].update(current_markets=len(latest),current_received=sum(r['oi'] is not None for r in latest.values()),coverage_unknown=False)
            result['markets']=list(latest.values())
            for sym in SYMBOLS:
                a,b=scores[sym[:3]],scores[sym[3:]]
                result['pairs'][sym]=dict(score=statistics.mean(a)-statistics.mean(b) if a and b else None,
                    risk=max([abs(x) for x in a+b]+[abs(r['change_1h']) for r in latest.values() if r['category']!='policy' and r['currency'] in (sym[:3],sym[3:],'GLOBAL') and r['change_1h'] is not None],default=None),coverage=len(a)+len(b),base_coverage=len(a),quote_coverage=len(b))
    except sqlite3.Error:result['status']='waiting for collector'
    return result

def capture(db,key,symbol,now,pm):
    p=pm.get('pairs',{}).get(symbol,{})
    if p.get('score') is not None and pm.get('enabled'):
        db.execute('INSERT OR IGNORE INTO pm_samples VALUES(?,?,?,?,?,?,?)',(*key,symbol,now,p['score'],p['risk'],p['coverage']))

def performance(rows):
    values=[r['net_bp'] for r in rows]
    equity=peak=dd=0
    for value in values:
        equity+=value;peak=max(peak,equity);dd=max(dd,peak-equity)
    gain=sum(v for v in values if v>0); loss=-sum(v for v in values if v<0)
    return dict(n=len(values),net=sum(values),win_rate=sum(v>0 for v in values)/len(values) if values else None,
                profit_factor=gain/loss if loss else None,drawdown=dd)

def retrospective(db,key,root):
    # Retrospective price histories are not contemporaneous quotes. Never use for live decisions.
    path=Path(root)/'polymarket.sqlite3'
    if not enabled(root) or not path.exists():return []
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as h:
        try:
            metas=h.execute("SELECT token,currency,direction,expiry,first_seen FROM pm_meta WHERE category='policy'").fetchall()
            rows=db.execute("""SELECT r.strategy,t.symbol,t.side,t.at,t.net_bp,t.stress_bp
              FROM trials t JOIN rules r ON r.account=t.account AND r.server=t.server AND r.id=t.rule
              WHERE t.account=? AND t.server=? AND r.feature='baseline' AND t.status='closed' ORDER BY t.at""",key).fetchall()
            groups={}
            for r in rows:
                scores={r['symbol'][:3]:[],r['symbol'][3:]:[]}
                for token,currency,direction,expiry,first_seen in metas:
                    if currency not in scores or expiry<=r['at'] or first_seen>r['at']:continue
                    values=[]
                    for target in (r['at']-3600,r['at']):
                        v=h.execute("SELECT prob FROM pm_history WHERE token=? AND at BETWEEN ? AND ? ORDER BY at DESC LIMIT 1",(token,target-3600,target)).fetchone()
                        if v:values.append(v[0])
                    if len(values)==2:scores[currency].append(direction*(values[1]-values[0])*100)
                a,b=scores.values()
                if not a or not b:continue
                score=statistics.mean(a)-statistics.mean(b)
                groups.setdefault((r['strategy'],r['symbol']),[]).append((r,score*(1 if r['side']=='BUY' else -1)))
            return [dict(strategy=st,symbol=s,baseline=performance([r for r,_ in g]),filtered=performance([r for r,v in g if v>=2]),stress_delta_bp=sum(r['stress_bp'] for r,v in g if v>=2)-sum(r['stress_bp'] for r,_ in g),status='retrospective / selection bias') for (st,s),g in groups.items()]
        except sqlite3.Error:return []

def compare(db,key):
    # Match the exact baseline candidate and quote outcome; skipped trades count as zero.
    rows=db.execute("""SELECT r.strategy,t.symbol,t.side,t.at,t.status,t.net_bp,t.stress_bp,p.score,p.risk
      FROM trials t JOIN rules r ON r.account=t.account AND r.server=t.server AND r.id=t.rule
      JOIN pm_samples p ON p.account=t.account AND p.server=t.server AND p.symbol=t.symbol AND p.at=t.at
      WHERE t.account=? AND t.server=? AND r.feature='baseline' ORDER BY t.at""",key).fetchall()
    out=[]
    for strategy in STRATEGIES:
        for symbol in SYMBOLS:
            group=[r for r in rows if r['strategy']==strategy and r['symbol']==symbol]
            closed=[r for r in group if r['status']=='closed']
            def accept(r):
                signed=r['score']*(1 if r['side']=='BUY' else -1)
                if strategy in ('D_CARRY','E_ROLLOVER'):return signed>=0 and r['risk']<10
                if strategy in ('C_REVERSAL','J_DIVERGENCE'):return signed>=2 and r['risk']>=2
                return signed>=2
            selected=[r for r in closed if accept(r)]
            n=len(closed)
            out.append(dict(strategy=strategy,symbol=symbol,n=n,selected=len(selected),missing=sum(r['status']=='missing' for r in group),
              pending=sum(r['status']=='pending' for r in group),baseline_bp=sum(r['net_bp'] for r in closed) if n else None,
              filtered_bp=sum(r['net_bp'] for r in selected) if n else None,
              stress_delta_bp=sum(r['stress_bp'] for r in selected)-sum(r['stress_bp'] for r in closed) if n else None,
              baseline_metrics=performance(closed),filtered_metrics=performance(selected),holdout_baseline=performance(closed[int(n*.7):]),holdout_filtered=performance([r for r in closed[int(n*.7):] if accept(r)]),status='descriptive only' if n>=30 else 'collecting'))
    return out

def ai_payload(pm,root):
    # Explicit independent permission; never raw contracts, prices, IDs or market text.
    if not enabled(root) or config(root).get('free_api_scope_confirmed') is not True or config(root).get('derived_ai_scope_confirmed') is not True:return {}
    return {s:dict(direction='up' if p['score']>2 else 'down' if p['score']<-2 else 'neutral',
                   risk='high' if p['risk']>=10 else 'normal',coverage=p['coverage'])
            for s,p in pm.get('pairs',{}).items() if p.get('score') is not None}


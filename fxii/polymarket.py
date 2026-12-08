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
    return c.get('local_research') is True and c.get('free_api_scope_confirmed') is True and type(c.get('budget_jpy')) is int and c['budget_jpy']==0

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

def array(x):
    return json.loads(x) if isinstance(x,str) else x

def normalize(m,now):
    try:
        q=m['question']; kind=classify(q)
        exp=stamp(m.get('endDate')); updated=stamp(m.get('updatedAt'))
        if not kind or not m.get('active') or m.get('closed') or not exp or exp<=now or updated is None or not 0<=now-updated<=MAX_AGE:return None
        outcomes=array(m['outcomes']);tokens=array(m['clobTokenIds'])
        if outcomes!=['Yes','No'] or len(tokens)!=2 or not re.fullmatch(r'\d{1,80}',str(tokens[0])):return None
        vol=number(m.get('volume24hr'));liq=number(m.get('liquidityNum'))
        if vol is None or liq is None or vol<1000 or liq<1000:return None
        return dict(token=str(tokens[0]),currency=kind[0],direction=kind[1],question=q[:300],volume=vol,liquidity=liq,expiry=exp)
    except (KeyError,TypeError,ValueError,AttributeError):return None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def get_json(host,path,params):
    if (host,path) not in {('gamma-api.polymarket.com','/markets'),('clob.polymarket.com','/book'),('clob.polymarket.com','/prices-history'),('data-api.polymarket.com','/oi')}:
        raise ValueError('Unsupported public endpoint')
    url='https://'+host+path+'?'+urlencode(params)
    with build_opener(NoRedirect()).open(Request(url,headers={'User-Agent':'Fx-II-local-research/1.0','Accept':'application/json'}),timeout=8) as r:
        raw=r.read(4_000_001)
    if len(raw)>4_000_000:raise ValueError('response limit')
    return json.loads(raw)

def book(value,now):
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
        try:
            markets=[]
            for offset in (0,100,200,300):
                rows=fetch('gamma-api.polymarket.com','/markets',dict(active='true',closed='false',limit=100,offset=offset,order='volume24hr',ascending='false'))
                if not isinstance(rows,list):raise ValueError('market schema')
                markets.extend(x for m in rows if (x:=normalize(m,clock())))
                if len(rows)<100:break
            selected=[]
            for currency in BANKS:
                selected.extend(sorted((m for m in markets if m['currency']==currency),key=lambda m:(m['expiry'],-m['volume']))[:4])
            observations=[]
            for m in {m['token']:m for m in selected}.values():
                if not enabled(root):return 'permission disabled'
                b=book(fetch('clob.polymarket.com','/book',{'token_id':m['token']}),clock())
                if b:
                    t,p,s=b; observations.append((m['token'],clock(),t,m['currency'],m['direction'],m['question'],p,s,m['volume'],m['liquidity'],m['expiry']))
            with db:
                db.executemany('INSERT OR IGNORE INTO pm_observation VALUES(?,?,?,?,?,?,?,?,?,?,?)',observations)
                state('status','received' if observations else 'no qualified markets');state('success',clock())
            return 'received' if observations else 'no qualified markets'
        except Exception as e:
            code=e.code if isinstance(e,HTTPError) else None
            with db:
                state('status','HTTP '+str(code) if code else type(e).__name__)
                state('retry_at',clock()+(86400 if code in (401,403,451) else 1800))
            return 'failed'

def snapshot(root,now):
    result=dict(budget_jpy=0,spent_jpy=0,enabled=enabled(root),execution_enabled=False,
                external_ai_enabled=enabled(root) and config(root).get('derived_ai_scope_confirmed') is True,status='permission unconfirmed',markets=[],pairs={})
    if not result['enabled']:return result
    try:
        with closing(sqlite3.connect((Path(root)/'polymarket.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            st=dict(db.execute('SELECT name,value FROM pm_state'))
            result.update(status=st.get('status','waiting'),last_success=number(st.get('success')))
            rows=db.execute('SELECT * FROM pm_observation WHERE at BETWEEN ? AND ? AND source_at BETWEEN ? AND ? AND expiry>? ORDER BY at DESC',(now-MAX_AGE,now,now-MAX_AGE,now,now)).fetchall()
            latest={}
            for r in rows:latest.setdefault(r['token'],dict(r))
            scores={c:[] for c in BANKS}
            for r in latest.values():
                old=db.execute('SELECT prob FROM pm_observation WHERE token=? AND at BETWEEN ? AND ? AND source_at<=? ORDER BY at DESC LIMIT 1',(r['token'],now-4500,now-3600,now-3600)).fetchone()
                r['change_1h']=None if not old else round((r['prob']-old[0])*100,3)
                if old:scores[r['currency']].append(r['direction']*r['change_1h'])
            result['markets']=list(latest.values())
            for sym in SYMBOLS:
                a,b=scores[sym[:3]],scores[sym[3:]]
                result['pairs'][sym]=dict(score=statistics.mean(a)-statistics.mean(b) if a and b else None,
                    risk=max(map(abs,a+b)) if a and b else None,coverage=len(a)+len(b))
    except sqlite3.Error:result['status']='waiting for collector'
    return result

def capture(db,key,symbol,now,pm):
    p=pm.get('pairs',{}).get(symbol,{})
    if p.get('score') is not None and pm.get('enabled'):
        db.execute('INSERT OR IGNORE INTO pm_samples VALUES(?,?,?,?,?,?,?)',(*key,symbol,now,p['score'],p['risk'],p['coverage']))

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
              status='descriptive only' if n>=30 else 'collecting'))
    return out

def ai_payload(pm,root):
    # Explicit independent permission; never raw contracts, prices, IDs or market text.
    if not enabled(root) or config(root).get('derived_ai_scope_confirmed') is not True:return {}
    return {s:dict(direction='up' if p['score']>2 else 'down' if p['score']<-2 else 'neutral',
                   risk='high' if p['risk']>=10 else 'normal',coverage=p['coverage'])
            for s,p in pm.get('pairs',{}).items() if p.get('score') is not None}

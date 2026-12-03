"""Read-only guard for updating Python/UI while broker-protected demo positions exist.
No MT4 commands, no DB changes, no automatic rearm or order review.
"""
import argparse,json,math,sqlite3,time
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from .bridge import Bridge,rows
from .config import home
from .demo_transport import evidence,EXECUTOR_VERSION,SYMBOLS
from .settlement_audit import capture,identity,number,write_json

def check_database(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
        mode=db.execute("SELECT value FROM kv WHERE key='demo_mode_v1'").fetchone()
        if mode and mode[0]!='off':raise ValueError('Demo mode not off')
        if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown') LIMIT 1").fetchone():raise ValueError('Unresolved demo order')
        if db.execute("SELECT 1 FROM commands WHERE status IN ('pending','publishing','sent','unknown') LIMIT 1").fetchone():raise ValueError('Unresolved legacy command')

def check_wire(root,now):
    if (root/'demo_v040'/'arm.txt').exists():raise ValueError('Active or leftover demo lease')
    for path,count,expiry in ((root/'demo_v040'/'command.csv',15,14),(root/'command.csv',12,10)):
        if not path.exists():continue
        rr=rows(path)
        if len(rr)!=1 or len(rr[0])!=count or int(rr[0][expiry])>=now:raise ValueError('Unexpired or malformed command file')
    for path in (root/'demo_v040'/'command.tmp',root/'demo_v040'/'arm.tmp',root/'command.tmp'):
        if path.exists():raise ValueError('Incomplete wire publication')

def position_map(sample,orders):
    out={}
    for s in SYMBOLS:
        pair=sample['pairs'][s];q=pair['quote']
        if not 0<=q['quote_age_seconds']<=120 or not 0<number(q['bid'])<number(q['ask']):raise ValueError('Fresh pair quote required')
        for p in pair['positions']:
            if p['symbol']!=s or p['magic']!=260112 or type(p['ticket'])!=int or p['ticket']<=0 or p['ticket'] in out or type(p['opened'])!=int or p['opened']<=0:raise ValueError('Invalid or duplicate position identity')
            price,lots,sl,tp=map(number,(p['price'],p['lots'],p['sl'],p['tp']))
            bid,ask=number(q['bid']),number(q['ask'])
            if min(price,lots,sl,tp)<=0:raise ValueError('Broker SL and TP both required')
            if not (p['side']=='BUY' and sl<bid<tp or p['side']=='SELL' and tp<ask<sl):raise ValueError('Position not protected at observed executable quote')
            out[p['ticket']]={k:p[k] for k in ('ticket','symbol','side','lots','price','sl','tp','opened','magic')}
    # Executor counts *all* account orders, including pending and other magic numbers.
    if type(orders)!=int or orders!=len(out) or orders>1:raise ValueError('Account orders do not equal known single Fx_II position or flat')
    return out

def read_evidence(bridge=None,db_path=None):
    b=bridge or Bridge();db_path=db_path or home()/'fxii.sqlite3'
    check_database(db_path);check_wire(b.path,time.time())
    primary=b.snapshot();ident=identity(primary);engine=SimpleNamespace(bridge=b)
    first=evidence(engine,primary)
    if first['version']!=EXECUTOR_VERSION:raise ValueError('Unexpected executor version')
    sample=capture(b);last=b.snapshot()
    if identity(last)!=ident or (sample['account'],sample['server'],sample['currency'])!=ident:raise ValueError('Account identity changed')
    final=evidence(engine,last)
    if final['version']!=EXECUTOR_VERSION or first['orders']!=final['orders']:raise ValueError('Order count changed during snapshot; retry preflight')
    positions=position_map(sample,final['orders'])
    check_database(db_path);check_wire(b.path,time.time())
    return dict(schema='position_safe_v1',account=ident[0],server=ident[1],currency=ident[2],
        observed_utc=sample['observed_utc'],positions=list(positions.values()),
        broker_epochs={s:sample['pairs'][s]['quote']['epoch'] for s in SYMBOLS},
        history={s:sample['pairs'][s]['history'] for s in SYMBOLS},
        executor_orders=final['orders'],executor_version=final['version'])

def reconcile(before,after):
    if any(before[k]!=after[k] for k in ('schema','account','server','currency','executor_version')):raise ValueError('Deployment account identity changed')
    if datetime.fromisoformat(after['observed_utc'])<datetime.fromisoformat(before['observed_utc']):raise ValueError('Evidence time reversed')
    old={p['ticket']:p for p in before['positions']};new={p['ticket']:p for p in after['positions']}
    if set(new)-set(old):raise ValueError('New or replacement position detected')
    for t,p in new.items():
        if p!=old[t]:raise ValueError('Position details or SL/TP changed')
    closed=[]
    for t in old.keys()-new.keys():
        p=old[t];s=p['symbol']
        if any(int(r[0])==t for r in before['history'][s]):raise ValueError('Open ticket already present in baseline closed history')
        matches=[r for r in after['history'][s] if int(r[0])==t]
        if len(matches)!=1:raise ValueError('Missing or ambiguous closed ticket history')
        r=matches[0]
        if (r[1]!=p['side'] or number(r[2])!=number(p['lots']) or number(r[3])!=number(p['price']) or int(r[8])!=p['opened']
            or int(r[9])<max(p['opened'],before['broker_epochs'][s]-120) or int(r[9])>after['broker_epochs'][s]+120
            or int(r[10])!=p['magic'] or r[11]!=s):raise ValueError('Closed ticket identity or time mismatch')
        closed.append(t)
    # A matching closed record establishes closure, not whether SL, TP or manual close caused it.
    return dict(status='POSITION_SAFE_PASS',retained=sorted(new),closed_history_matched=sorted(closed),executor_orders=after['executor_orders'],execution_enabled=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['capture','verify']);p.add_argument('--baseline',required=True,type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();root=Bridge().path.resolve();db=(home()/'fxii.sqlite3').resolve()
    for path in (a.baseline,a.output):
        if path is not None and (path.resolve()==db or path.resolve()==root or root in path.resolve().parents):raise ValueError('Evidence output must not touch bridge or production DB')
    data=read_evidence()
    if a.phase=='capture':
        if a.baseline.exists():raise ValueError('Baseline already exists')
        write_json(a.baseline,data)
        print(json.dumps(dict(status='POSITION_SAFE_BASELINE_PASS',positions=data['positions'],executor_orders=data['executor_orders'],execution_enabled=False),allow_nan=False))
    else:
        result=reconcile(json.loads(a.baseline.read_text(encoding='utf-8')),data)
        if a.output:write_json(a.output,data)
        print(json.dumps(result,allow_nan=False))
    return 0

if __name__=='__main__':raise SystemExit(main())

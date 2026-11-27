"""Demo transport rehearsal. No live or broker order dispatch until executor verified."""
import json, time, os
from .bridge import rows
SERVER='RakutenSecurities-Demo'
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')

def evidence(engine,primary):
    if not primary or primary.get('demo')!=1 or primary.get('server')!=SERVER or primary.get('currency')!='JPY' or primary.get('age_seconds',999)>35:raise ValueError('Rakuten JPY demo required')
    p=engine.bridge.path/'demo_v040'/'executor.csv'
    now=time.time()
    if not -5<=now-p.stat().st_mtime<=15:raise ValueError('Stale executor heartbeat')
    r=rows(p)
    if len(r)!=1 or len(r[0])!=8:raise ValueError('Malformed executor heartbeat')
    a,s,t,enabled,allowed,count,version,currency=r[0]
    if (int(a),s,currency)!=(primary['account'],SERVER,'JPY') or abs(now-int(t))>15 or enabled not in ('0','1') or allowed not in ('0','1') or int(count)<0 or version!='1.000':raise ValueError('Executor mismatch')
    return dict(connected=True,enabled=enabled=='1',trade_allowed=allowed=='1',orders=int(count),version=version)

def status(engine,primary):
    try:e=evidence(engine,primary)
    except (ValueError,OSError,TypeError,KeyError):e={'connected':False}
    with engine.store.connect() as db:
        orders=[dict(r) for r in db.execute('SELECT id,symbol,action,status,detail,ticket FROM demo_transport ORDER BY id DESC LIMIT 50')]
    return dict(mode='protocol_rehearsal',execution_enabled=False,executor=e,orders=orders)

def stop(engine):
    engine.store.set('paper_enabled_v1','false')
    engine.store.set('comparison_enabled_v1','false')
    engine.store.set('demo_mode_v1','off')
    p=engine.bridge.path/'demo_v040'/'arm.txt'
    p.unlink(missing_ok=True)

def reconcile(store,account,server,order_id,*,ticket,verified):
    """Record operator-reviewed outcome, never resend an ambiguous order."""
    if verified is not True or server!=SERVER or type(account)!=int or account<=0:raise ValueError('Explicit verified demo identity required')
    if ticket is not None and (type(ticket)!=int or ticket<=0):raise ValueError('Invalid ticket')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT * FROM demo_transport WHERE id=? AND account=? AND server=?',(order_id,account,server)).fetchone()
        if not r or r['status']!='unknown':raise ValueError('Unknown unresolved order required')
        db.execute('UPDATE demo_transport SET status=?,ticket=?,detail=? WHERE id=?',('reconciled',ticket,'Operator reviewed MT4 account history',order_id))

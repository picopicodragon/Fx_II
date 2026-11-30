"""Local evidence collection for the explicitly armed price-only demo trial."""
import json,time
from .settlement_audit import capture,identity
from .manual_swap import current

STATUS='demo_settlement_status_v1'
INTERVAL=60
MAX_AGE=30*86400

def record(engine,primary,now,*,phase,decision_id=None,order_id=None):
    if phase not in ('pre_entry','followup'):raise ValueError('Invalid evidence phase')
    ident=identity(primary)
    sample=capture(engine.bridge)
    if (sample['account'],sample['server'],sample['currency'])!=ident:
        raise ValueError('Settlement sample identity mismatch')
    if phase=='pre_entry' and any(p['positions'] for p in sample['pairs'].values()):
        raise ValueError('Settlement pre-entry sample not flat')
    sample['operator_reference']=current(engine.store,primary,now)
    sample['settlement_verified']=False
    with engine.store.connect() as db:
        db.execute('INSERT INTO demo_settlement_evidence(account,server,at,phase,decision_id,order_id,data) VALUES(?,?,?,?,?,?,?)',
                   (ident[0],ident[1],now,phase,decision_id,order_id,json.dumps(sample,allow_nan=False)))
    engine.store.set(STATUS,'SAVED')
    return sample

def tick(engine,primary,now=None):
    now=time.time() if now is None else now
    try:ident=identity(primary)
    except (ValueError,KeyError,TypeError):return
    with engine.store.connect() as db:
        rows=db.execute("SELECT id,decision_id,payload,created FROM demo_transport WHERE account=? AND server=? AND action='OPEN' AND status IN ('publishing','sent','unknown','acknowledged') AND created>=? ORDER BY id DESC",
                        (ident[0],ident[1],now-MAX_AGE)).fetchall()
        order=None
        for row in rows:
            try:
                if json.loads(row['payload']).get('ranking',{}).get('ranking_policy')=='price_only_trial':
                    order=row;break
            except (ValueError,TypeError,AttributeError):continue
        if order is None:return
        last=db.execute("SELECT MAX(at) FROM demo_settlement_evidence WHERE account=? AND server=? AND order_id=?",(ident[0],ident[1],order['id'])).fetchone()[0]
    key='demo_settlement_attempt:'+str(ident[0])+':'+str(order['id'])
    try:attempt=float(engine.store.get(key,'0'))
    except (ValueError,TypeError):attempt=0
    if 0<=now-max(last or 0,attempt)<INTERVAL:return
    engine.store.set(key,str(now))
    try:record(engine,primary,now,phase='followup',decision_id=order['decision_id'],order_id=order['id'])
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError):
        engine.store.set(STATUS,'SAMPLE_UNAVAILABLE')

def status(store):
    with store.connect() as db:
        count=db.execute('SELECT COUNT(*) FROM demo_settlement_evidence').fetchone()[0]
    return dict(samples=count,last_status=store.get(STATUS,''),settlement_verified=False,production_approved=False)

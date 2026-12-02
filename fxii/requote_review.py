"""Explicitly reconcile an existing UNCERTAIN_138 OPEN only, never send orders."""
import argparse,json,sqlite3,time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from .bridge import Bridge,rows
from .config import home
from .settlement_audit import capture,identity,number
from .demo_transport import evidence,SYMBOLS,EXECUTOR_VERSION

SCHEMA="CREATE TABLE IF NOT EXISTS demo_requote_reviews (\n order_id INTEGER PRIMARY KEY, at REAL NOT NULL, evidence TEXT NOT NULL\n);"

def fingerprint(sample,ident):
    if (sample['account'],sample['server'],sample['currency'])!=ident or set(sample['pairs'])!=set(SYMBOLS):
        raise ValueError('Evidence identity or pair set mismatch')
    histories={}
    for symbol,p in sample['pairs'].items():
        if p['positions']:raise ValueError('Position observed; no-fill review refused')
        for row in p['history']:
            if len(row)!=12 or row[-1]!=symbol or row[-2]!='260112' or int(row[0]) in histories:raise ValueError('Invalid history')
            histories[int(row[0])]=row
    adjustments={}
    for row in sample['balance_adjustments']:
        if len(row)!=6 or int(row[0])!=ident[0] or row[1] in adjustments:raise ValueError('Invalid adjustments')
        adjustments[row[1]]=row
    return number(sample['balance']),histories,adjustments

def inspect(db,bridge,order_id,now):
    if db.execute("SELECT value FROM kv WHERE key='demo_mode_v1'").fetchone()[0]!='off':raise ValueError('Demo must already be off')
    root=bridge.path/'demo_v040'
    if (root/'arm.txt').exists():raise ValueError('Active arm file present')
    p=bridge.snapshot();ident=identity(p)
    e=evidence(SimpleNamespace(bridge=bridge),p)
    if e['orders']!=0 or e['version']!=EXECUTOR_VERSION:raise ValueError('Flat executor required')
    o=db.execute("SELECT * FROM demo_transport WHERE id=? AND account=? AND server=? AND action='OPEN' AND status='unknown' AND detail='UNCERTAIN_138' AND ticket IS NULL",(order_id,*ident[:2])).fetchone()
    if not o or now<o['expires']+120:raise ValueError('Exact expired requote order required')
    if db.execute("SELECT 1 FROM demo_transport WHERE id<>? AND (status IN ('publishing','sent','unknown') OR id>?)",(order_id,order_id)).fetchone():raise ValueError('Other unresolved or newer order exists')
    rr=rows(root/'ack.csv')
    if len(rr)!=1 or len(rr[0])!=7:raise ValueError('ACK unavailable')
    a=rr[0];at=int(a[6])
    if (int(a[0]),int(a[1]),a[2],a[3],a[4],int(a[5]))!=(order_id,*ident[:2],'OPEN','UNCERTAIN_138',0) or not o['created']-2<=at<=o['expires']:
        raise ValueError('Exact requote ACK mismatch')
    baseline=db.execute("SELECT at,data FROM demo_settlement_evidence WHERE account=? AND server=? AND decision_id=? AND phase='pre_entry' AND at<=? ORDER BY at DESC LIMIT 1",(*ident[:2],o['decision_id'],o['created'])).fetchone()
    if not baseline or o['created']-baseline['at']>60:raise ValueError('Fresh pre-entry evidence required')
    old=json.loads(baseline['data']);key=fingerprint(old,ident)
    samples=db.execute("SELECT at,data FROM demo_settlement_evidence WHERE account=? AND server=? AND order_id=? AND phase='followup' ORDER BY at",(*ident[:2],order_id)).fetchall()
    later=[s for s in samples if s['at']>=o['expires']]
    if len(later)<2 or later[-1]['at']-later[0]['at']<60 or later[-1]['at']<o['expires']+120:raise ValueError('Insufficient post-expiry observations')
    for s in samples:
        if fingerprint(json.loads(s['data']),ident)!=key:raise ValueError('Observed balance, history, adjustments or positions changed')
    current=capture(bridge)
    if fingerprint(current,ident)!=key or number(p['balance'])!=key[0]:raise ValueError('Current broker evidence changed')
    final=bridge.snapshot()
    if identity(final)!=ident or number(final['balance'])!=key[0] or evidence(SimpleNamespace(bridge=bridge),final)['orders']!=0 or (root/'arm.txt').exists():raise ValueError('Final flat evidence changed')
    result=dict(order_id=order_id,symbol=o['symbol'],original_status=o['status'],original_detail=o['detail'],ack_utc=at,observations=len(samples),post_expiry_observations=len(later),balance_delta_jpy=0,history_unchanged=True,adjustments_unchanged=True,positions_observed=0,execution_enabled=False,reviewed=False)
    return result,dict(result=result,original_order=dict(o),ack=a,baseline=old,current=current)

def run(path,bridge,order_id,confirm=False):
    mode='rw' if confirm else 'ro'
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode='+mode,uri=True,timeout=15)) as db:
        db.row_factory=sqlite3.Row
        if not confirm:db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN IMMEDIATE' if confirm else 'BEGIN')
        try:
            result,record=inspect(db,bridge,order_id,time.time())
            if confirm:
                result['reviewed']=True
                db.execute(SCHEMA)
                db.execute('INSERT INTO demo_requote_reviews VALUES(?,?,?)',(order_id,time.time(),json.dumps(record,allow_nan=False)))
                changed=db.execute("UPDATE demo_transport SET status='reconciled',detail='UNCERTAIN_138; operator reviewed no fill' WHERE id=? AND status='unknown' AND detail='UNCERTAIN_138' AND ticket IS NULL",(order_id,)).rowcount
                if changed!=1:raise ValueError('Order changed')
                db.execute("UPDATE kv SET value=? WHERE key='demo_block_v2'",('Requote reviewed; explicit re-arm required',))
                db.execute("INSERT INTO events(at,level,kind,message) VALUES(?,'INFO','demo_review',?)",(time.time(),f'Order {order_id}: requote reviewed; no fill observed; no re-arm'))
                db.commit()
            return result
        except Exception:
            db.rollback();raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--order-id',type=int,required=True)
    p.add_argument('--confirm',action='store_true')
    args=p.parse_args()
    print(json.dumps(run(home()/'fxii.sqlite3',Bridge(),args.order_id,args.confirm),ensure_ascii=True,indent=2))

if __name__=='__main__':main()

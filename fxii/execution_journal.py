"""Persistent rehearsal journal; intentionally has no broker transport.
Only plans computed by trusted Python code may enter this journal.
A simulated acknowledgement is never evidence of a broker execution.
"""
import json
import math
import time
from .execution_plan import CAPS, positive

def _audit(db, i, now, status, detail):
    db.execute("INSERT INTO execution_audit(intent_id,at,status,detail) VALUES(?,?,?,?)",(i,now,status,detail))

def _expire(db, now):
    rows=db.execute("SELECT id FROM execution_intents WHERE status='prepared' AND expires<=?",(now,)).fetchall()
    for row in rows:
        db.execute("UPDATE execution_intents SET status='expired',updated=?,detail='expired before rehearsal' WHERE id=?",(now,row[0]))
        _audit(db,row[0],now,"expired","expired before rehearsal")

def prepare(store, account, server, decision_id, plan, *, demo, ttl=45):
    """Internal only. Never accept a plan from a public HTTP request."""
    if demo is not True or type(account) is not int or account<=0 or not isinstance(server,str) or not server or len(server)>200:
        raise ValueError("Demo identity required")
    if type(decision_id) is not int or decision_id<=0 or type(ttl) is not int or not 1<=ttl<=45:
        raise ValueError("Invalid decision or TTL")
    if plan.get("execution_enabled") is not False or plan.get("symbol") not in CAPS or plan.get("side") not in ("BUY","SELL"):
        raise ValueError("Only disabled risk plans accepted")
    for k in ("lots","sl","tp","planned_loss_jpy","margin_jpy","notional_jpy","leverage"):
        positive(plan.get(k))
    if plan["leverage"]>CAPS[plan["symbol"]] or (plan["side"]=="BUY" and plan["sl"]>=plan["tp"]) or (plan["side"]=="SELL" and plan["sl"]<=plan["tp"]):
        raise ValueError("Invalid plan limits")
    payload=json.dumps(plan,sort_keys=True,allow_nan=False)
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now=time.time()
        _expire(db,now)
        old=db.execute("SELECT id,payload FROM execution_intents WHERE account=? AND server=? AND symbol=? AND decision_id=?",(account,server,plan["symbol"],decision_id)).fetchone()
        if old:
            if old["payload"]!=payload:raise ValueError("Decision payload changed")
            return old["id"]
        if db.execute("SELECT 1 FROM execution_intents WHERE account=? AND server=? AND status='prepared'",(account,server)).fetchone():
            raise ValueError("Account already has a prepared intent")
        i=db.execute("INSERT INTO execution_intents(account,server,symbol,decision_id,created,expires,status,payload,updated) VALUES(?,?,?,?,?,?,?,?,?)",(account,server,plan["symbol"],decision_id,now,now+ttl,"prepared",payload,now)).lastrowid
        _audit(db,i,now,"prepared","rehearsal only")
        return i

def finish_rehearsal(store, intent_id, *, accepted):
    """Consume an intent at most once; no actual acknowledgement or ticket."""
    if type(accepted) is not bool:raise ValueError("Invalid result")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now=time.time()
        _expire(db,now)
        r=db.execute("SELECT status FROM execution_intents WHERE id=?",(intent_id,)).fetchone()
        if not r or r["status"]!="prepared":return False
        status="simulated_accepted" if accepted else "simulated_rejected"
        db.execute("UPDATE execution_intents SET status=?,updated=?,detail='no broker order' WHERE id=?",(status,now,intent_id))
        _audit(db,intent_id,now,status,"no broker order")
        return True

def report(store):
    with store.connect() as db:
        # GET is read-only; expiration is derived until next write transaction.
        now=time.time()
        rows=[dict(r) for r in db.execute("SELECT id,symbol,decision_id,created,expires,status,updated,detail,payload FROM execution_intents ORDER BY id DESC LIMIT 50")]
        for r in rows:
            if r["status"]=="prepared" and r["expires"]<=now:r["status"]="expired"
            r["payload"]=json.loads(r["payload"])
        return dict(mode="rehearsal_only",execution_enabled=False,intents=rows)

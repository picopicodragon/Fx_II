"""Isolated paper execution. No MT4 commands. Explicit caller-provided fresh quote."""
import json,time,math
from .execution_plan import positive,Contract
from .execution_journal import _audit,_expire

def fill(store,intent_id,c,*,account,server,demo):
    """Atomic paper fill; no actual ticket, no live account."""
    c.validate()
    if demo is not True:raise ValueError("Demo only")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now=time.time();_expire(db,now)
        r=db.execute("SELECT * FROM execution_intents WHERE id=?",(intent_id,)).fetchone()
        if not r or r["status"]!="prepared":return False
        if (r["account"],r["server"],r["symbol"])!=(account,server,c.symbol):raise ValueError("Identity mismatch")
        p=json.loads(r["payload"]);side=p["side"]
        entry=c.ask if side=="BUY" else c.bid
        # Never increase notional or stop risk beyond the stored plan.
        loss=(entry-p["sl"] if side=="BUY" else p["sl"]-entry)*p["lots"]*c.size*c.quote_to_jpy
        notional=entry*p["lots"]*c.size*c.quote_to_jpy
        rr=(p["tp"]-entry if side=="BUY" else entry-p["tp"])*p["lots"]*c.size*c.quote_to_jpy
        valid=(loss>0 and loss<=p["planned_loss_jpy"]+1e-7 and notional<=p["notional_jpy"]+1e-7 and rr>=loss*1.3-1e-7 and c.margin_per_lot_jpy*p["lots"]<=p["margin_jpy"]+1e-7 and c.min_lot<=p["lots"]<=c.max_lot and math.isclose(p["lots"]/c.lot_step,round(p["lots"]/c.lot_step),abs_tol=1e-8))
        count=db.execute("SELECT COUNT(*) FROM paper_positions WHERE account=? AND server=? AND closed IS NULL",(account,server)).fetchone()[0]
        # Initial integration is deliberately flat-only: cannot reserve across portfolios yet.
        if not valid or count:
            db.execute("UPDATE execution_intents SET status='simulated_rejected',updated=?,detail='paper risk changed or portfolio not flat' WHERE id=?",(now,intent_id))
            _audit(db,intent_id,now,"simulated_rejected","paper risk changed or portfolio not flat")
            return False
        db.execute("INSERT INTO paper_positions(intent_id,account,server,symbol,side,lots,size,opened,entry,sl,tp) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(intent_id,account,server,c.symbol,side,p["lots"],c.size,now,entry,p["sl"],p["tp"]))
        db.execute("UPDATE execution_intents SET status='paper_open',updated=?,detail='simulated fill only' WHERE id=?",(now,intent_id))
        _audit(db,intent_id,now,"paper_open","simulated fill only")
        return True

def mark(store,c,*,account,server,demo,close=False):
    """Close at observed executable side, not an invented stop fill. Gaps may exceed stop risk."""
    c.validate()
    if demo is not True:raise ValueError("Demo only")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        out=[]
        for r in db.execute("SELECT * FROM paper_positions WHERE account=? AND server=? AND symbol=? AND closed IS NULL",(account,server,c.symbol)).fetchall():
            if not math.isclose(c.size,r["size"],rel_tol=1e-9):raise ValueError("Contract changed")
            buy=r["side"]=="BUY";price=c.bid if buy else c.ask
            stop=price<=r["sl"] if buy else price>=r["sl"]
            take=price>=r["tp"] if buy else price<=r["tp"]
            if not (stop or take or close):continue
            reason="SL" if stop else "TP" if take else "manual_paper"
            pnl=(price-r["entry"])*(1 if buy else -1)*r["lots"]*r["size"]*c.quote_to_jpy
            if not math.isfinite(pnl):raise ValueError("Invalid P/L")
            now=time.time()
            db.execute("UPDATE paper_positions SET closed=?,exit=?,pnl_jpy=?,close_reason=? WHERE intent_id=?",(now,price,pnl,reason,r["intent_id"]))
            db.execute("UPDATE execution_intents SET status='paper_closed',updated=?,detail=? WHERE id=?",(now,reason,r["intent_id"]))
            _audit(db,r["intent_id"],now,"paper_closed",reason)
            out.append(dict(intent_id=r["intent_id"],pnl_jpy=pnl,reason=reason))
        return out

def report(store,account,server):
    with store.connect() as db:
        rs=[dict(r) for r in db.execute("SELECT * FROM paper_positions WHERE account=? AND server=? ORDER BY intent_id DESC LIMIT 100",(account,server))]
        total=db.execute("SELECT COUNT(*),COALESCE(SUM(pnl_jpy),0) FROM paper_positions WHERE account=? AND server=? AND closed IS NOT NULL",(account,server)).fetchone()
    return dict(mode="paper_only",execution_enabled=False,closed_count=total[0],realized_price_pnl_jpy=total[1],swap_verified=False,commission_verified=False,positions=rs)

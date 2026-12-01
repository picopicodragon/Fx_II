"""Explicit closed demo review; retain original ACK and evidence."""
import json,time
from .settlement_audit import capture,number,identity
from . import demo_transport as transport

def blocked(db):
    return db.execute("""SELECT 1 FROM demo_transport t
        WHERE t.status IN ('publishing','sent','unknown')
        OR (t.status='acknowledged' AND NOT EXISTS
          (SELECT 1 FROM demo_order_reviews r WHERE r.order_id=t.id AND r.account=t.account
           AND r.server=t.server AND r.ticket=t.ticket)) LIMIT 1""").fetchone() is not None

def review(engine,primary,order_id,ticket,confirm=False):
    if type(order_id)!=int or type(ticket)!=int or min(order_id,ticket)<=0:raise ValueError('Exact order and ticket required')
    account,server,_=identity(primary)
    e=transport.evidence(engine,primary)
    if e['orders']!=0 or e['version']!=transport.EXECUTOR_VERSION:raise ValueError('Flat executor required')
    if engine.store.get('demo_mode_v1','off')!='off':raise ValueError('Stop demo entries before review')
    sample=capture(engine.bridge)
    if (sample['account'],sample['server'],sample['currency'])!=(account,server,'JPY') or any(p['positions'] for p in sample['pairs'].values()):raise ValueError('Flat matching settlement sample required')
    if number(sample['balance'])!=number(primary['balance']):raise ValueError('Balance changed during review')
    with engine.store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchone():raise ValueError('Unresolved request')
        order=db.execute("SELECT * FROM demo_transport WHERE id=? AND account=? AND server=? AND ticket=? AND action='OPEN' AND status='acknowledged'",(order_id,account,server,ticket)).fetchone()
        if not order:raise ValueError('Matching acknowledged OPEN required')
        baseline=db.execute("SELECT data FROM demo_settlement_evidence WHERE account=? AND server=? AND decision_id=? AND phase='pre_entry' AND at<=? ORDER BY at DESC LIMIT 1",(account,server,order['decision_id'],order['created'])).fetchone()
        if not baseline:raise ValueError('Pre-entry evidence required')
        old=json.loads(baseline['data'])
        if (old['account'],old['server'],old['currency'])!=(account,server,'JPY') or any(p['positions'] for p in old['pairs'].values()):raise ValueError('Invalid baseline')
        def histories(x):
            out={}
            for symbol,p in x['pairs'].items():
                for row in p['history']:
                    if len(row)!=12 or row[-1]!=symbol or row[-2]!='260112' or int(row[0]) in out:raise ValueError('Invalid trade history')
                    out[int(row[0])]=row
            return out
        a,b=histories(old),histories(sample)
        if set(b)-set(a)!={ticket} or any(b.get(k)!=v for k,v in a.items()):raise ValueError('Unexplained or incomplete trade history')
        row=b[ticket];payload=json.loads(order['payload'])
        if row[-1]!=order['symbol'] or row[1]!=payload['side'] or number(row[2])!=number(payload['lots']) or int(row[9])<int(row[8]):raise ValueError('Ticket details mismatch')
        aa={v[1]:v for v in old['balance_adjustments']};bb={v[1]:v for v in sample['balance_adjustments']}
        if any(bb.get(k)!=v for k,v in aa.items()):raise ValueError('Balance history discontinuity')
        net=sum((number(row[i]) for i in (5,6,7)),number(0))
        adj=sum((number(v[3]) for k,v in bb.items() if k not in aa),number(0))
        delta=number(sample['balance'])-number(old['balance'])
        if abs(delta-net-adj)>number('.01'):raise ValueError('Balance reconciliation mismatch')
        result=dict(order_id=order_id,ticket=ticket,symbol=order['symbol'],side=row[1],lots=row[2],open_price=row[3],close_price=row[4],pnl_jpy=row[5],swap_jpy=row[6],commission_jpy=row[7],net_jpy=str(net),adjustments_jpy=str(adj),balance_delta_jpy=str(delta),settlement_verified=False,execution_enabled=False,reviewed=bool(confirm))
        if confirm:
            db.execute('INSERT OR IGNORE INTO demo_order_reviews VALUES(?,?,?,?,?,?)',(order_id,account,server,ticket,time.time(),json.dumps(dict(result=result,sample=sample),allow_nan=False)))
    if confirm:engine.store.event('INFO','demo_review',f'Closed demo order {order_id} reviewed; separate arm required')
    return result

def loss_budget(store,primary,settings,now):
    """Conservative realized loss budget: no gains offset losses.
    Rolling 24 hours from review; lifetime loss ceiling, not equity drawdown.
    Never reset on re-arm or capital setting changes.
    """
    capital=settings.virtual_capital_jpy
    daily=total=number(0)
    with store.connect() as db:
        rows=db.execute('SELECT at,evidence FROM demo_order_reviews WHERE account=? AND server=? ORDER BY order_id',(primary['account'],primary['server'])).fetchall()
    for row in rows:
        data=json.loads(row['evidence'])['result']
        loss=max(number(0),-number(data['net_jpy']))+max(number(0),-number(data['adjustments_jpy']))
        total+=loss
        if row['at']>=now-86400:daily+=loss
    remaining=min(number(capital)*number(min(3,settings.daily_loss_limit_pct))/100-daily,
                  number(capital)*number(min(8,settings.max_drawdown_pct))/100-total)
    if remaining<=number('.02'):raise ValueError('Reviewed demo cumulative loss limit reached')
    return float(remaining)

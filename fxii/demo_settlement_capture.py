"""Local evidence collection for the explicitly armed price-only demo trial."""
import json,time,sqlite3
from decimal import Decimal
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
    if phase=='pre_entry':
        if any(p['positions'] for p in sample['pairs'].values()):
            raise ValueError('Settlement pre-entry sample not flat')
        if abs(sample['balance']-primary['balance'])>.01:
            raise ValueError('Balance changed before settlement baseline')
        if decision_id is None:raise ValueError('Decision required for settlement baseline')
    sample['operator_reference']=current(engine.store,primary,now)
    sample['settlement_verified']=False
    with engine.store.connect() as db:
        db.execute('INSERT INTO demo_settlement_evidence(account,server,at,phase,decision_id,order_id,data) VALUES(?,?,?,?,?,?,?)',
                   (ident[0],ident[1],now,phase,decision_id,order_id,json.dumps(sample,allow_nan=False,separators=(',',':'))))
    engine.store.set(STATUS,'SAVED')
    return sample

def tick(engine,primary,now=None):
    now=time.time() if now is None else now
    try:ident=identity(primary)
    except (ValueError,KeyError,TypeError):return
    with engine.store.connect() as db:
        rows=db.execute("SELECT id,decision_id,payload,created,symbol,ticket FROM demo_transport WHERE account=? AND server=? AND action='OPEN' AND status IN ('publishing','sent','unknown','acknowledged') AND created>=? ORDER BY id DESC",
                        (ident[0],ident[1],now-MAX_AGE)).fetchall()
    for order in reversed(rows):
        try:
            if json.loads(order['payload']).get('ranking',{}).get('ranking_policy') not in ('price_only_trial','manual_swap_trial'):continue
            with engine.store.connect() as db:
                last=db.execute("SELECT MAX(at) FROM demo_settlement_evidence WHERE account=? AND server=? AND order_id=?",(ident[0],ident[1],order['id'])).fetchone()[0]
            followup(engine,primary,now,ident,order,last)
        except (ValueError,TypeError,AttributeError,sqlite3.Error):continue

def followup(engine,primary,now,ident,order,last):
    key='demo_settlement_attempt:'+str(ident[0])+':'+str(order['id'])
    try:attempt=float(engine.store.get(key,'0'))
    except (ValueError,TypeError):attempt=0
    if 0<=now-max(last or 0,attempt)<INTERVAL:return
    close_key='demo_settlement_close_seen:'+str(ident[0])+':'+str(order['id'])
    try:closed_at=float(engine.store.get(close_key,'0'))
    except (ValueError,TypeError):closed_at=0
    # Keep recording for one day after the first observed history row for this
    # specific order ticket. Missing history is not treated as a closed trade.
    if closed_at and now-closed_at>=86400:return
    engine.store.set(key,str(now))
    try:
        sample=record(engine,primary,now,phase='followup',decision_id=order['decision_id'],order_id=order['id'])
        ticket=order['ticket']
        p=sample['pairs'].get(order['symbol'],{})
        if ticket and not any(v.get('ticket')==ticket for v in p.get('positions',[])) and any(int(r[0])==ticket for r in p.get('history',[])):
            if not closed_at:engine.store.set(close_key,str(now))
        elif closed_at:engine.store.set(close_key,'0')
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError,sqlite3.Error):
        engine.store.set(STATUS,'SAMPLE_UNAVAILABLE')

def status(store,primary=None):
    # For compatibility with local unit tests, an omitted primary returns
    # aggregate counts only. The web route always scopes to a fresh account.
    out=dict(samples=0,last_status='',settlement_verified=False,production_approved=False)
    if primary is None:
        with store.connect() as db:
            out['samples']=db.execute('SELECT COUNT(*) FROM demo_settlement_evidence').fetchone()[0]
        out['last_status']=store.get(STATUS,'')
        return out
    try:account,server,_=identity(primary)
    except (ValueError,KeyError,TypeError):return out
    with store.connect() as db:
        out['samples']=db.execute('SELECT COUNT(*) FROM demo_settlement_evidence WHERE account=? AND server=?',(account,server)).fetchone()[0]
        latest=db.execute('SELECT * FROM demo_settlement_evidence WHERE account=? AND server=? ORDER BY id DESC LIMIT 1',(account,server)).fetchone()
        if latest is None:return out
        out['last_status']=store.get(STATUS,'')
        out['last_at']=latest['at']
        baseline=db.execute("SELECT data FROM demo_settlement_evidence WHERE account=? AND server=? AND phase='pre_entry' AND decision_id=? AND id<=? ORDER BY id DESC LIMIT 1",
                            (account,server,latest['decision_id'],latest['id'])).fetchone()
        if baseline is None:return out
        old=json.loads(baseline['data']);new=json.loads(latest['data'])
        if latest['order_id'] is not None:
            order=db.execute("SELECT symbol,payload FROM demo_transport WHERE account=? AND server=? AND id=?",(account,server,latest['order_id'])).fetchone()
            if order:
                ranking=json.loads(order['payload']).get('ranking',{})
                if ranking.get('ranking_policy')=='manual_swap_trial':
                    ref=ranking.get('operator_reference',{})
                    out['trial_scenario']=dict(symbol=order['symbol'],swap_jpy=ranking.get('swap_jpy'),days=ranking.get('days'),reference_date=ref.get('date'),basis=ref.get('basis'))
                    out['settlement_comparison_status']='ATTRIBUTION_AND_DAY_BASIS_REQUIRED'
    before={r[1]:r for r in old['balance_adjustments']}
    after={r[1]:r for r in new['balance_adjustments']}
    out['new_adjustment_count']=len(after.keys()-before.keys())
    out['new_adjustment_total_jpy']=str(sum((Decimal(after[k][3]) for k in after.keys()-before.keys()),Decimal(0)))
    out['history_discontinuity']=bool(before.keys()-after.keys() or any(before[k]!=after[k] for k in before.keys()&after.keys()))
    out['position_counts']={s:len(p['positions']) for s,p in new['pairs'].items()}
    out['comparison_scope']='baseline_vs_latest_account_wide_not_attributed'
    return out

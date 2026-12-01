"""Offline comparison of recorded demo rollover evidence; no order or network I/O.

Requires an explicit JST rollover instant. Amounts are scenarios, not attribution.
"""
import argparse,json,sqlite3
from contextlib import closing
from datetime import datetime,timedelta,timezone
from decimal import Decimal
from pathlib import Path
from .settlement_audit import number,settlement_scenario

JST=timezone(timedelta(hours=9))
WINDOW=20*60

def iso(t):return datetime.fromtimestamp(t,JST).isoformat()

def compare(order,rows,rollover):
    result=dict(order_id=order['id'],ticket=order['ticket'],symbol=order['symbol'],
                rollover_jst=iso(rollover),settlement_verified=False,production_approved=False,
                execution_enabled=False,attribution='unverified_account_wide_adjustments',
                status='INSUFFICIENT_BRACKETING_EVIDENCE')
    if order['status']!='acknowledged' or order['server']!='RakutenSecurities-Demo' or not order['ticket'] or order['created']>=rollover:
        return dict(result,status='NOT_ELIGIBLE_ORDER')
    before=[x for x in rows if rollover-WINDOW<=x['at']<rollover]
    after=[x for x in rows if rollover<=x['at']<=rollover+WINDOW]
    if not before or not after:return result
    a,b=max(before,key=lambda x:x['at']),max(after,key=lambda x:x['at'])
    old,new=(json.loads(x['data']) for x in (a,b))
    result.update(before_jst=iso(a['at']),after_jst=iso(b['at']),sample_gap_seconds=b['at']-a['at'],
                  first_post_sample_jst=iso(min(x['at'] for x in after)))
    if any((x['account'],x['server'],x['currency'])!=(order['account'],order['server'],'JPY') for x in (old,new)):
        return dict(result,status='IDENTITY_MISMATCH')
    symbol=order['symbol'];ticket=order['ticket'];p=json.loads(order['payload'])
    side=p['side'];lots=number(p['lots'])
    def pos(x):return [v for v in x['pairs'][symbol]['positions'] if v['ticket']==ticket]
    pre,post=pos(old),pos(new)
    if len(pre)!=1 or len(post)!=1:
        return dict(result,status='TICKET_NOT_OBSERVED_ON_BOTH_SIDES')
    if any(v['side']!=side or number(v['lots'])!=lots for v in (pre[0],post[0])):
        return dict(result,status='POSITION_CHANGED')
    result['other_fxii_positions_observed']=any(
        v['ticket']!=ticket for x in (old,new) for pair in x['pairs'].values() for v in pair['positions'])
    arows={x[1]:x for x in old['balance_adjustments']}
    brows={x[1]:x for x in new['balance_adjustments']}
    discontinuity=bool(arows.keys()-brows.keys() or any(arows[k]!=brows[k] for k in arows.keys()&brows.keys()))
    newrows=[brows[k] for k in sorted(brows.keys()-arows.keys())]
    delta=number(new['balance'])-number(old['balance'])
    adj=sum((number(x[3]) for x in newrows),Decimal(0))
    result.update(balance_delta_jpy=str(delta),new_adjustment_total_jpy=str(adj),
                  new_adjustments=[dict(ticket=x[1],broker_epoch=x[2],amount_jpy=x[3],kind=x[4],comment=x[5]) for x in newrows],
                  history_discontinuity=discontinuity,order_swap_delta_jpy=str(number(post[0]['swap'])-number(pre[0]['swap'])),
                  fxii_trade_history_changed=any(old['pairs'][s]['history']!=new['pairs'][s]['history'] for s in old['pairs']))
    q=old['pairs'][symbol]['quote'];units=lots*number(q['contract_size'])
    result['units']=str(units)
    ref=p.get('ranking',{}).get('operator_reference',{})
    # The entry reference is not necessarily the effective rollover reference.
    live_ref=old.get('operator_reference') or {}
    result['reference_at_entry']=ref.get('date')
    result['reference_at_before']=live_ref.get('date')
    native='USD' if symbol=='AUDUSD' else 'JPY'
    # No exact rollover conversion available for AUDUSD: report native only.
    scenarios=[]
    def add(source,amount):
        for days in (1,3):
            v=number(amount)*units*days/Decimal(10000)
            item=dict(source=source,assumed_days=days,native_currency=native,unrounded_native=str(v))
            if native=='JPY':item['rounded_jpy']=settlement_scenario(amount,units,native,basis='per_day',days=days)
            scenarios.append(item)
    if q['swap_type']==0:
        add('MT4_type0_points',number(q['swap_long' if side=='BUY' else 'swap_short'])*number(q['point'])*10000)
    for name,value in (('entry_operator_reference',ref),('pre_rollover_operator_reference',live_ref)):
        if value.get('basis') in ('assume_daily','confirmed_daily') and symbol in value.get('pairs',{}):
            add(name,value['pairs'][symbol]['buy' if side=='BUY' else 'sell'])
    result['scenarios']=scenarios
    result['status']='REVIEW_REQUIRED' if delta or adj or number(result['order_swap_delta_jpy']) or discontinuity or newrows else 'NO_OBSERVED_CHANGE'
    result['cautions']=['Actual rollover day count and effective public rate require independent confirmation.',
                        'Only Fx_II magic positions are observed; unrelated orders may exist.',
                        'Balance adjustments and order swap changes are separate evidence; do not sum automatically.',
                        'No confirmed settlement or source selection follows from a numerical match.']
    return result

def read_report(db_path,order_id,rollover):
    path=Path(db_path).resolve()
    if not path.is_file():raise ValueError('Database missing')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        row=db.execute('SELECT * FROM demo_transport WHERE id=? AND action=\'OPEN\'',(order_id,)).fetchone()
        if not row:raise ValueError('Order missing')
        rows=db.execute('SELECT at,data FROM demo_settlement_evidence WHERE account=? AND server=? AND order_id=? AND at BETWEEN ? AND ? ORDER BY at',
                        (row['account'],row['server'],order_id,rollover-WINDOW,rollover+WINDOW)).fetchall()
        return compare(row,rows,rollover)

def main():
    from .config import home
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--order-id',type=int,required=True)
    parser.add_argument('--rollover-jst',required=True,help='ISO 8601 timestamp with explicit +09:00 offset')
    parser.add_argument('--database',type=Path,default=home()/'fxii.sqlite3')
    args=parser.parse_args()
    try:
        at=datetime.fromisoformat(args.rollover_jst)
        if at.utcoffset()!=timedelta(hours=9):raise ValueError('Explicit JST offset required')
        result=read_report(args.database,args.order_id,at.timestamp())
        print(json.dumps(result,ensure_ascii=True,indent=2,allow_nan=False))
    except (ValueError,KeyError,TypeError,ArithmeticError,sqlite3.Error,OSError) as ex:
        print(json.dumps(dict(status='EVIDENCE_UNAVAILABLE',reason=str(ex),settlement_verified=False,production_approved=False)))
        return 2
    return 0

if __name__=='__main__':raise SystemExit(main())

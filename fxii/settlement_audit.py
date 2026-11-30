"""Local, read-only Rakuten demo settlement evidence. Never submits orders."""
from decimal import Decimal, ROUND_FLOOR
from datetime import datetime, timezone
import argparse, json, math, time
from pathlib import Path

from .bridge import Bridge, rows
from .portfolio import Observer
from .broker_evidence import AUDUSDObserver

SERVER = 'RakutenSecurities-Demo'
SYMBOLS = ('USDJPY','MXNJPY','AUDJPY','AUDUSD')

def number(x):
    if isinstance(x,bool): raise ValueError('Boolean is not an amount')
    d = Decimal(str(x))
    if not d.is_finite(): raise ValueError('Nonfinite amount')
    return d

def settlement_scenario(amount, units, currency, *, basis, days=None, close_bid=None, close_ask=None):
    """One hypothetical rollover, with explicitly supplied basis and close rate.

    Signed floor implements receipt truncation and payment round-up in magnitude.
    Never infers the days from the displayed amount or position holding duration.
    """
    amount, units = number(amount), number(units)
    if units <= 0 or units != units.to_integral_value(): raise ValueError('Invalid units')
    if basis == 'per_day':
        if type(days) is not int or not 0 <= days <= 30: raise ValueError('Verified day count required')
        amount *= days
    elif basis != 'rollover_total' or days is not None:
        raise ValueError('Explicit, non-duplicated amount basis required')
    v = amount * units / Decimal(10000)
    if currency == 'USD':
        v = v.quantize(Decimal('.01'),rounding=ROUND_FLOOR)
        bid, ask = number(close_bid), number(close_ask)
        if not 0 < bid <= ask: raise ValueError('Invalid rollover closing rate')
        v *= bid if v >= 0 else ask
    elif currency != 'JPY': raise ValueError('Unsupported native currency')
    return int(v.to_integral_value(rounding=ROUND_FLOOR))

def fresh_rows(path, max_age):
    if not 0 <= time.time()-path.stat().st_mtime <= max_age:
        raise ValueError('Stale '+path.name)
    return rows(path)

def identity(q):
    if not q or q.get('demo') != 1 or q.get('server') != SERVER or q.get('currency') != 'JPY' or q.get('account',0)<=0:
        raise ValueError('Rakuten JPY demo only')
    if not 0 <= q['age_seconds'] <= 35:
        raise ValueError('Stale state')
    return q['account'],q['server'],q['currency']

def capture(bridge=None):
    """Read four symbol exports and one account-wide adjustments file.
    Snapshot consistency checks are conservative, not an atomic MT4 transaction.
    """
    root=bridge or Bridge()
    first=root.snapshot(); ident=identity(first)
    bridges={'USDJPY':root,'MXNJPY':Observer('MXNJPY',root.path/'observe'/'MXNJPY'),
             'AUDJPY':Observer('AUDJPY',root.path/'observe'/'AUDJPY'),
             'AUDUSD':AUDUSDObserver(root.path/'observe'/'AUDUSD')}
    pairs={}
    for symbol,b in bridges.items():
        q=b.snapshot()
        if identity(q)!=ident or q['symbol']!=symbol:
            raise ValueError('Pair identity changed')
        positions=b.positions()
        for p in positions:
            if p['symbol']!=symbol or p['ticket']<=0 or p['side'] not in ('BUY','SELL') or not math.isfinite(p['lots']) or p['lots']<=0 or not math.isfinite(p['swap']):
                raise ValueError('Invalid position evidence')
        history=fresh_rows(b.path/'history.csv',180)
        if any(len(r)!=12 or r[-1]!=symbol or r[-2]!='260112' for r in history):
            raise ValueError('Invalid history evidence')
        if any(not math.isfinite(float(r[i])) for r in history for i in (5,6,7)):
            raise ValueError('Invalid trade amounts')
        pairs[symbol]={'positions':positions,'history':history,'quote':{k:q[k] for k in
            ('bid','ask','contract_size','point','swap_type','swap_long','swap_short','quote_age_seconds','epoch')}}
    adjustments=fresh_rows(root.path/'balance_adjustments.csv',180)
    seen=set()
    for r in adjustments:
        if len(r)!=6 or int(r[0])!=ident[0] or r[4] not in ('6','7') or int(r[1])<=0 or int(r[2])<=0 or not number(r[3]).is_finite() or r[1] in seen:
            raise ValueError('Invalid/duplicate balance adjustment evidence')
        seen.add(r[1])
    last=root.snapshot()
    if identity(last)!=ident or first['balance']!=last['balance']:
        raise ValueError('Account or balance changed during sample')
    offset=root.clock_offset(ident[0])
    # All raw evidence is local. Do not use order-filtered positions as account-wide proof.
    return {'schema':'fxii_settlement_sample_v1','observed_utc':datetime.now(timezone.utc).isoformat(),
        'account':ident[0],'server':SERVER,'currency':'JPY','balance':last['balance'],
        'broker_offset_seconds':offset,'pairs':pairs,'balance_adjustments':adjustments,
        'position_scope':'Fx_II magic 260112 only; other orders may exist',
        'settlement_verified':False}

def summarize(current, previous=None):
    pairs=current['pairs']
    out={'observed_utc':current['observed_utc'],'position_counts':{s:len(p['positions']) for s,p in pairs.items()},
         'history_counts':{s:len(p['history']) for s,p in pairs.items()},
         'balance_adjustment_count':len(current['balance_adjustments']),
         'settlement_verified':False,'production_approved':False}
    out['status']='POSITION_EVIDENCE_PRESENT' if any(out['position_counts'].values()) else 'NO_FXII_POSITION'
    if previous:
        if (current['account'],current['server'])!=(previous['account'],previous['server']):
            raise ValueError('Account changed; start a new evidence series')
        old={r[1]:r for r in previous['balance_adjustments']}
        new={r[1]:r for r in current['balance_adjustments']}
        out['new_adjustment_count']=len(new.keys()-old.keys())
        out['history_discontinuity']=bool(old.keys()-new.keys() or any(old[k]!=new[k] for k in old.keys()&new.keys()))
        out['balance_changed']=current['balance']!=previous['balance']
        out['status']='REVIEW_REQUIRED' if out['new_adjustment_count'] or out['history_discontinuity'] or out['balance_changed'] else out['status']
    # Even a matching change is not settlement confirmation: deposits, trades and
    # unrelated positions must be reconciled independently with the broker ledger.
    return out

def write_json(path, obj):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj,ensure_ascii=True,allow_nan=False,indent=2)+'\n',encoding='utf-8')
    temp.replace(path)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',required=True,type=Path)
    parser.add_argument('--minutes',type=int,default=0)
    args=parser.parse_args()
    if not 0<=args.minutes<=1440: parser.error('minutes must be between 0 and 1440')
    root=Bridge(); output=args.output.resolve()
    if output==root.path.resolve() or root.path.resolve() in output.parents:
        parser.error('Never write into the MT4 bridge')
    output.mkdir(parents=True,exist_ok=False)
    end=time.monotonic()+args.minutes*60
    previous=None; count=0; errors=0
    while True:
        try:
            current=capture(root)
            summary=summarize(current,previous)
            count+=1
            write_json(output/('sample_%06d.json'%count),current)
            previous=current
        except (OSError,ValueError,KeyError,TypeError,ArithmeticError) as exc:
            errors+=1
            summary={'status':'SAMPLE_UNAVAILABLE','error_type':type(exc).__name__,'settlement_verified':False}
        summary.update(samples=count,failed_samples=errors)
        write_json(output/'summary.json',summary)
        print(json.dumps(summary,ensure_ascii=True),flush=True)
        if summary['status']=='SAMPLE_UNAVAILABLE' and previous is not None:
            # Stop on possible identity conflict; do not silently join segments.
            return 2
        if time.monotonic()>=end: return 0 if count else 2
        time.sleep(min(60,max(0,end-time.monotonic())))

if __name__=='__main__':
    raise SystemExit(main())

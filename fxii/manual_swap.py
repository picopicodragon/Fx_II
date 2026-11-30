"""Operator-entered swap references and non-dispatch scenario ranking.

No network, no automatic order permission, no inferred actual rollover schedule.
"""
import json, re, time
from datetime import datetime
from decimal import Decimal
from .official_swap import JST
from .settlement_audit import settlement_scenario
from .demo_rank import scenario

KEY='manual_swap_reference_v1'
CURRENCIES={'USDJPY':'JPY','MXNJPY':'JPY','AUDJPY':'JPY','AUDUSD':'USD'}
BASES=('unknown','assume_daily')

def identity(q):
    if not q or q.get('demo')!=1 or q.get('server')!='RakutenSecurities-Demo' or q.get('currency')!='JPY' or type(q.get('account')) is not int or q['account']<=0:
        raise ValueError('Rakuten JPY demo required')
    if not 0<=q.get('age_seconds',999)<=35:raise ValueError('Stale account feed')
    return q['account']

def day(now):
    return datetime.fromtimestamp(now,JST).date().isoformat()

def validate(body,now):
    if not isinstance(body,dict) or set(body)!= {'date','basis','pairs'} or body['date']!=day(now) or body['basis'] not in BASES:
        raise ValueError('Current JST date and explicit amount basis required')
    pairs=body['pairs']
    if not isinstance(pairs,dict) or set(pairs)!=set(CURRENCIES):raise ValueError('Four complete pairs required')
    result={}
    for symbol,currency in CURRENCIES.items():
        row=pairs[symbol]
        if not isinstance(row,dict) or set(row)!= {'buy','sell'}:raise ValueError('Both directions required')
        pattern=r'[+-]?\d{1,5}' if currency=='JPY' else r'[+-]?\d{1,3}(?:\.\d{1,2})?'
        out={}
        for side in ('buy','sell'):
            value=row[side]
            if not isinstance(value,str) or not re.fullmatch(pattern,value):raise ValueError('Invalid amount or unit precision')
            d=Decimal(value)
            if abs(d)>(10000 if currency=='JPY' else 100):raise ValueError('Amount outside audit bound')
            out[side]=str(d)
        result[symbol]=out
    return dict(date=body['date'],basis=body['basis'],pairs=result)

def register(store,primary,body,now=None):
    now=time.time() if now is None else now
    account=identity(primary); value=validate(body,now)
    store.set(KEY,json.dumps(dict(account=account,registered_at=now,value=value),allow_nan=False))
    return value

def current(store,primary,now=None):
    now=time.time() if now is None else now
    try:
        account=identity(primary); saved=json.loads(store.get(KEY,'{}'))
        if saved['account']!=account or not 0<=now-saved['registered_at']<=86400:return None
        return validate(saved['value'],now)
    except (ValueError,TypeError,KeyError,OverflowError):return None

def cash(reference,symbol,side,lots,size,primary):
    """One displayed amount as a hypothetical rollover total, not actual cash."""
    if side not in ('BUY','SELL') or symbol not in CURRENCIES:raise ValueError('Invalid pair or side')
    if not reference:return None
    kw={}
    if symbol=='AUDUSD':
        if not 0<=primary.get('quote_age_seconds',999)<=120:raise ValueError('Stale USD conversion')
        kw=dict(close_bid=primary['bid'],close_ask=primary['ask'])
    units=Decimal(str(lots))*Decimal(str(size))
    return settlement_scenario(reference['pairs'][symbol][side.lower()],units,CURRENCIES[symbol],basis='rollover_total',**kw)

def rank_plan(c,r,side,confidence,reference,primary,days):
    single=cash(reference,c.symbol,side,r['lots'],c.size,primary)
    # This is explicitly a scenario of N separate ordinary one-day credits.
    # Never present it as the actual calendar/settlement forecast.
    projected=single*days if reference and reference['basis']=='assume_daily' else None
    out=scenario(c,r,side,confidence,projected,days)
    out.update(single_rollover_scenario_jpy=single,source='operator_reference' if reference else 'price_only',
               basis=reference['basis'] if reference else 'unavailable',settlement_verified=False,
               execution_enabled=False)
    return out

def preview(engine,primary,pairs,state,settings,mode,now=None):
    from .demo_auto import plan_candidate
    now=time.time() if now is None else now
    reference=current(engine.store,primary,now)
    out=dict(at=now,reference=reference,candidates=[],excluded=[],execution_enabled=False,
             settlement_verified=False,ranking_basis='daily_assumption' if reference and reference['basis']=='assume_daily' else 'price_only')
    try:
        account=identity(primary)
        if mode!='open':raise ValueError('Market not open for preview')
        if (state.get('account'),state.get('server'))!=(account,primary['server']):raise ValueError('Decision identity unavailable')
        if set(pairs)!=set(CURRENCIES) or not all(p.get('ready') and p.get('positions')==[] for p in pairs.values()):
            raise ValueError('Complete flat portfolio evidence required')
    except (ValueError,TypeError,KeyError) as e:
        out['excluded'].append(str(e));return out
    for symbol in CURRENCIES:
        try:
            _,payload,c,r,conf=plan_candidate(engine,primary,pairs,state,settings,symbol,now)
            x=rank_plan(c,r,payload['side'],conf,reference,primary,settings.swing_days)
            out['candidates'].append(dict(symbol=symbol,side=payload['side'],lots=payload['lots'],**x))
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError) as e:
            out['excluded'].append(symbol+': '+str(e))
    out['candidates'].sort(key=lambda x:(-x['score_jpy'],x['symbol']))
    return out

"""Operator-entered swap references for previews and explicitly armed demo trials.

No network, no live execution, no inferred actual rollover schedule.
"""
import json, re, time
from datetime import datetime,timedelta
from decimal import Decimal
from .official_swap import JST
from .market import NY
from .settlement_audit import settlement_scenario
from .demo_rank import scenario

KEY='manual_swap_reference_v1'
CURRENCIES={'USDJPY':'JPY','MXNJPY':'JPY','AUDJPY':'JPY','AUDUSD':'USD'}
BASES=('unknown','assume_daily','confirmed_daily')
DAILY_BASES=('assume_daily','confirmed_daily')
VALIDITY_HOURS=48
VALIDITY_SECONDS=VALIDITY_HOURS*3600

def identity(q):
    if not q or q.get('demo')!=1 or q.get('server')!='RakutenSecurities-Demo' or q.get('currency')!='JPY' or type(q.get('account')) is not int or q['account']<=0:
        raise ValueError('Rakuten JPY demo required')
    if not 0<=q.get('age_seconds',999)<=35:raise ValueError('Stale account feed')
    return q['account']

def day(now):
    return datetime.fromtimestamp(now,JST).date().isoformat()

def next_rollover(now):
    """Informational next nominal Rakuten MT4 rollover, including closed days.

    Tokyo morning corresponds to the preceding New York afternoon.
    Evaluate DST for the candidate cutoff itself, not the registration date.
    This is not the manual reference validity boundary.
    """
    d=datetime.fromtimestamp(now,JST)
    for offset in (0,1):
        date=d.date()+timedelta(days=offset)
        winter=datetime(date.year,date.month,date.day,7,tzinfo=JST)
        cutoff=winter-timedelta(hours=1) if winter.astimezone(NY).dst() else winter
        if now<cutoff.timestamp():return cutoff.timestamp()
    raise ValueError('Unable to determine next rollover')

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
    saved=json.dumps(dict(account=account,registered_at=now,value=value),allow_nan=False)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO manual_swap_history(account,server,day,at,data) VALUES(?,?,?,?,?)',
                   (account,primary['server'],value['date'],now,json.dumps(value,allow_nan=False)))
        db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(KEY,saved))
    return value

def active_record(store,now):
    """Validate original registration, never re-date it at midnight."""
    try:
        saved=json.loads(store.get(KEY,'{}'))
        at=saved['registered_at']
        if type(at) not in (float,int) or not 0<=now-at:return None
        # Derive expiry from original registration even for pre-upgrade records.
        # No re-registration, renewal or change to the stored history date.
        expires=at+VALIDITY_SECONDS
        if now>=expires:return None
        return dict(account=saved['account'],value=validate(saved['value'],at),expires_at=expires)
    except (ValueError,TypeError,KeyError,ArithmeticError,OSError):return None

def current_record(store,primary,now=None):
    now=time.time() if now is None else now
    try:
        account=identity(primary); saved=active_record(store,now)
        return saved if saved and saved['account']==account else None
    except (ValueError,TypeError,KeyError,ArithmeticError):return None

def current(store,primary,now=None):
    saved=current_record(store,primary,now)
    return saved['value'] if saved else None

def expiry_jst(record):
    return datetime.fromtimestamp(record['expires_at'],JST).isoformat() if record else None

def required(store,primary,now=None):
    ref=current(store,primary,now)
    if not ref or ref['basis'] not in DAILY_BASES:
        raise ValueError('Current manual daily swap reference required')
    return ref

def history_view(store,primary,now=None):
    now=time.time() if now is None else now
    saved=current_record(store,primary,now)
    active=saved['value'] if saved else None
    out=dict(reference=active,previous=None,draft=None,history_days=0,averages={},changes={},
             validity_hours=VALIDITY_HOURS,expires_at_jst=expiry_jst(saved),next_rollover_jst=datetime.fromtimestamp(next_rollover(now),JST).isoformat(),
             current_date=day(now),eligible=bool(active and active['basis'] in DAILY_BASES),
             settlement_verified=False,execution_enabled=False)
    try:account=identity(primary)
    except (ValueError,KeyError,TypeError):return out
    today=datetime.fromtimestamp(now,JST).date()
    cutoff=(today-timedelta(days=29)).isoformat()
    with store.connect() as db:
        rows=db.execute("SELECT day,data FROM manual_swap_history WHERE account=? AND server=? AND day<=? AND at<=? AND (day>=? OR id=(SELECT id FROM manual_swap_history WHERE account=? AND server=? AND day<? AND at<=? ORDER BY day DESC,id DESC LIMIT 1)) ORDER BY day DESC,id DESC",
                        (account,primary['server'],today.isoformat(),now,cutoff,account,primary['server'],cutoff,now)).fetchall()
    by_day={}
    for row in rows:
        if row['day'] not in by_day:by_day[row['day']]=json.loads(row['data'])
    latest=next(iter(by_day.values()),None)
    if latest is None:
        try:
            legacy=json.loads(store.get(KEY,'{}'))
            if legacy['account']==account and 0<=now-legacy['registered_at']:
                value=legacy['value']
                stamp=datetime.strptime(value['date'],'%Y-%m-%d').replace(tzinfo=JST).timestamp()
                latest=validate(value,stamp)
                if latest['date']>today.isoformat():latest=None
        except (ValueError,KeyError,TypeError,ArithmeticError):pass
    out['draft']=active or latest
    comparison_date=active['date'] if active else today.isoformat()
    previous=next((v for d,v in by_day.items() if d<comparison_date),None)
    out['previous']=previous
    out['history_days']=sum(d>=cutoff for d in by_day)
    if active and previous and active['basis'] in DAILY_BASES and previous['basis'] in DAILY_BASES:
        for symbol in CURRENCIES:
            out['changes'][symbol]={}
            for side in ('buy','sell'):
                new,old=(Decimal(v['pairs'][symbol][side]) for v in (active,previous))
                out['changes'][symbol][side]=dict(delta=float(new-old),percent=float((new-old)/abs(old)*100) if old else None,
                    confirmed_basis=active['basis']==previous['basis']=='confirmed_daily')
    for n in (7,30):
        floor=(today-timedelta(days=n-1)).isoformat()
        values=[v for d,v in by_day.items() if d>=floor and v['basis']=='confirmed_daily']
        if not active:values=[v for v in values if v['date']!=today.isoformat()]
        result=dict(count=len(values),pairs={})
        if values:
            for symbol in CURRENCIES:
                result['pairs'][symbol]={side:float(sum(Decimal(v['pairs'][symbol][side]) for v in values)/len(values)) for side in ('buy','sell')}
        out['averages'][str(n)]=result
    return out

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
    projected=single*days if reference and reference['basis'] in DAILY_BASES else None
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
             settlement_verified=False,ranking_basis='daily_assumption' if reference and reference['basis'] in DAILY_BASES else 'price_only')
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

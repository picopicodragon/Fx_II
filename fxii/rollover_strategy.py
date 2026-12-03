"""Paper-only near-rollover hypothesis; no order transport."""
import json,math
from datetime import datetime
from .manual_swap import next_rollover,cash,JST

def window(now):
    at=next_rollover(now)
    if datetime.fromtimestamp(at,JST).weekday() not in (1,2,3,4) or not 1800<=at-now<=5400:
        raise ValueError('Outside nominal rollover entry window')
    return at

def scenario(c,r,side,reference,primary,move,now):
    at=window(now)
    if side!='BUY':raise ValueError('Rollover long-only research')
    if reference['basis'] not in ('assume_daily','confirmed_daily'):raise ValueError('Daily reference required')
    daily=cash(reference,c.symbol,side,r['lots'],c.size,primary)
    if daily<=0:raise ValueError('Positive carry required')
    pip=.01 if c.symbol.endswith('JPY') else .0001
    # One assumed credit, even on possible multiple-day dates. Exit spread
    # may expand; reserve at least one pip plus two ticks of slippage.
    unit=c.size*r['lots']*c.quote_to_jpy
    cost=(max(c.ask-c.bid,pip)+2*c.tick)*unit
    adverse=abs(move)*unit
    net=daily-cost-adverse
    stress=daily*.5-cost-adverse
    if stress<=0 or net<=0:raise ValueError('Rollover carry does not cover stressed costs')
    return dict(net_jpy=net,fx_jpy=-cost-adverse,swap_jpy=daily,score_jpy=net,
                daily_swap=daily,hours=(at+1800-now)/3600,stress_jpy=stress,
                confidence_proxy=None,rollover_at=at,exit_target=at+1800,
                exit_spread_cap=pip,assumed_days=1,rollover_cost_jpy=cost,
                adverse_jpy=adverse,rollover_basis='hypothetical_one_day_not_verified')

def exit_reason(row,q,now,reason):
    if reason in ('SL','TP','TRAIL'):return reason
    d=json.loads(row['detail']);at=d['rollover_at']
    if now>=at+5400:return 'ROLLOVER_TIMEOUT'
    if now>=d['exit_target'] and q.ask-q.bid<=d['exit_spread_cap']+1e-12:return 'ROLLOVER_EXIT'
    return None

def hypothetical_credit(row,now,reason):
    d=json.loads(row['detail']);at=d['rollover_at']
    # Conservative: never award a credit when first post-gap observation
    # triggers SL/TP; actual intragap execution timing is unknowable.
    if row['opened']<at<=now<=at+5400 and reason=='ROLLOVER_EXIT':
        return row['daily_swap']
    return 0

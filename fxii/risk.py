"""Deterministic trading limits. AI never controls volume/SL/TP."""
from __future__ import annotations
import math
import time
from decimal import Decimal, ROUND_FLOOR
from .config import Settings

class RiskRejected(ValueError):pass


def validate_quote(s,settings:Settings,require_tradable=True):
    if not s or not s['demo'] or s['symbol']!='USDJPY':raise RiskRejected('MT4 demo USDJPY is not connected')
    if s['age_seconds']>35 or s['quote_age_seconds']>120:raise RiskRejected('MT4 state or market quote is stale')
    if require_tradable and not s['trade_allowed']:raise RiskRejected('EA automated trading not enabled')
    if s['spread_pips']>settings.max_spread_pips:raise RiskRejected('Spread too wide')
    if s['equity']<=0 or s['free_margin']<=0:raise RiskRejected('Invalid equity or free margin')


def size_and_stops(s,atr,side,settings:Settings):
    if side not in ('BUY','SELL') or not math.isfinite(atr) or atr<=0:raise RiskRejected('Invalid direction/ATR')
    # MT4 MODE_TICKSIZE is expressed in points; MODE_TICKVALUE is account currency per tick per lot.
    if s['tick_size']<=0 or s['tick_value']<=0 or s['lot_step']<=0:raise RiskRejected('Broker did not report tick value/step')
    price=s['ask'] if side=='BUY' else s['bid']
    stop_distance=max(atr*settings.stop_atr_multiplier,(s['stop_level']+5)*s['point'] + (s['ask']-s['bid']),3*s['point'])
    take_distance=max(atr*settings.take_atr_multiplier,stop_distance*settings.min_reward_risk)
    digits=int(s['digits'])
    sl=round(price-stop_distance if side=='BUY' else price+stop_distance,digits)
    tp=round(price+take_distance if side=='BUY' else price-take_distance,digits)
    stop_distance=abs(price-sl)
    if stop_distance<=0:raise RiskRejected('Stop distance is zero')
    value_per_lot=(stop_distance/s['point']/s['tick_size'])*s['tick_value']
    if not math.isfinite(value_per_lot) or value_per_lot<=0:raise RiskRejected('Invalid tick monetary value')
    max_loss=s['equity']*min(settings.risk_per_trade_pct,settings.max_risk_per_trade_pct)/100
    raw_lots=min(max_loss/value_per_lot,s['max_lot'])
    step=Decimal(str(s['lot_step']))
    lots=float((Decimal(str(raw_lots))/step).to_integral_value(rounding=ROUND_FLOOR)*step)
    lots=round(lots,5)
    if lots<s['min_lot']:raise RiskRejected('Risk too small for minimum lot (no forced rounding up)')
    actual_risk_pct=(lots*value_per_lot/s['equity'])*100
    if actual_risk_pct>settings.risk_per_trade_pct+1e-6:raise RiskRejected('Calculated risk exceeds cap')
    return dict(lots=lots,sl=sl,tp=tp,risk_pct=round(actual_risk_pct,5),account=s['account'])


def controls(store,s,settings:Settings,positions,closing=False,manual=False):
    if closing:return
    validate_quote(s,settings)
    if not manual and not settings.auto_trade:raise RiskRejected('Automatic trading is paused')
    if len(positions)>=settings.max_open_positions:raise RiskRejected('Position limit reached')
    daily_key=time.strftime('daily_equity:%Y-%m-%d',time.gmtime(time.time()+9*3600))
    base=float(store.get(daily_key) or s['equity'])
    if store.get(daily_key) is None:store.set(daily_key,str(base))
    if s['equity']<base*(1-settings.daily_loss_limit_pct/100):raise RiskRejected('Daily equity loss cap breached')
    high=max(float(store.get('equity_high') or 0),s['equity'])
    store.set('equity_high',str(high))
    if s['equity']<high*(1-settings.max_drawdown_pct/100):raise RiskRejected('Maximum drawdown kill switch')
    last=float(store.get('last_trade_at') or 0)
    if time.time()-last < settings.min_minutes_between_trades*60:raise RiskRejected('Trade cooldown still active')

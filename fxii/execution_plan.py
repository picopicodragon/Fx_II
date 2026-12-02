"""Pure, observation-only execution planner. No broker IO or order publishing."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR
import math

CAPS={"USDJPY":3,"MXNJPY":1,"AUDJPY":2,"AUDUSD":2}
RISK={"USDJPY":.01,"MXNJPY":.005,"AUDJPY":.01,"AUDUSD":.01}
TRIAL_CAPS={"USDJPY":3,"MXNJPY":2,"AUDJPY":3,"AUDUSD":3}
TRIAL_RISK={"USDJPY":.015,"MXNJPY":.01,"AUDJPY":.015,"AUDUSD":.015}
TRIAL_CONFIDENCE=.65

def positive(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<=0:
        raise ValueError("Invalid positive input")
    return x

def nonnegative(x):
    if type(x) not in (int,float) or not math.isfinite(x) or x<0:
        raise ValueError("Invalid nonnegative input")
    return x

@dataclass(frozen=True)
class Contract:
    symbol:str
    bid:float
    ask:float
    size:float
    tick:float
    tick_value_jpy:float
    min_lot:float
    max_lot:float
    lot_step:float
    quote_to_jpy:float
    quote_age:float
    conversion_age:float
    margin_per_lot_jpy:float
    stop_distance:float

    def validate(self):
        if self.symbol not in CAPS:raise ValueError("Unsupported symbol")
        for n in (self.bid,self.ask,self.size,self.tick,self.tick_value_jpy,self.min_lot,self.max_lot,self.lot_step,self.quote_to_jpy,self.margin_per_lot_jpy):positive(n)
        for n in (self.quote_age,self.conversion_age,self.stop_distance):nonnegative(n)
        if self.ask<=self.bid or self.min_lot>self.max_lot or max(self.quote_age,self.conversion_age)>120:raise ValueError("Invalid or stale contract")
        if self.symbol.endswith("JPY") and self.quote_to_jpy!=1:raise ValueError("Invalid JPY conversion")
        if not math.isclose(self.tick_value_jpy,self.size*self.tick*self.quote_to_jpy,rel_tol=.02):raise ValueError("Tick value mismatch")
        if self.margin_per_lot_jpy>self.size*self.ask*self.quote_to_jpy:raise ValueError("Unexpected margin")
        if not math.isclose(self.min_lot/self.lot_step,round(self.min_lot/self.lot_step),rel_tol=1e-8):raise ValueError("Invalid lot grid")

@dataclass(frozen=True)
class Limits:
    equity:float
    actual_free:float
    virtual_free:float
    daily_start:float
    high_water:float
    gross:float=0
    stop_risk:float=0
    positions:int=0
    symbol_positions:int=0
    minutes_since_trade:float=180
    leverage_cap:float=5
    risk_cap:float=.05
    currency_gross:float=0
    currency_cap:float=3
    min_minutes_between_trades:int=180

def plan(c,l,side,atr,advisory,confidence,fund_side,decision_age,fund_age,market,*,demo,margin_verified,consistent,spread_cap_pips=2.5,demo_trial=False):
    risk_table=TRIAL_RISK if demo_trial is True else RISK
    cap_table=TRIAL_CAPS if demo_trial is True else CAPS
    confidence_floor=TRIAL_CONFIDENCE if demo_trial is True else .72
    c.validate()
    for n in (l.equity,l.actual_free,l.virtual_free,l.daily_start,l.high_water,l.leverage_cap,l.risk_cap,l.currency_cap,atr,spread_cap_pips):positive(n)
    for n in (l.gross,l.stop_risk,l.minutes_since_trade,l.currency_gross,decision_age,fund_age):nonnegative(n)
    if type(l.positions)!=int or type(l.symbol_positions)!=int or min(l.positions,l.symbol_positions)<0:raise ValueError("Invalid position counts")
    if demo is not True or margin_verified is not True or consistent is not True or market!="open":raise ValueError("Execution prerequisite missing")
    if side not in ("BUY","SELL") or side!=fund_side or type(confidence) not in (int,float) or not confidence_floor<=confidence<=1 or max(decision_age,fund_age)>7200:raise ValueError("Decision rejected")
    return _size_plan(c,l,side,atr,advisory,spread_cap_pips,risk_table,cap_table)

def research_plan(c,l,side,atr,advisory,market,*,spread_cap_pips=2.5):
    """Paper-only numerical sizing. Does not assert AI agreement or confidence."""
    c.validate()
    if market!='open' or side not in ('BUY','SELL'):raise ValueError('Research market or direction unavailable')
    for n in (l.equity,l.actual_free,l.virtual_free,l.daily_start,l.high_water,l.leverage_cap,l.risk_cap,l.currency_cap,atr,spread_cap_pips):positive(n)
    for n in (l.gross,l.stop_risk,l.minutes_since_trade,l.currency_gross):nonnegative(n)
    if type(l.positions)!=int or type(l.symbol_positions)!=int or min(l.positions,l.symbol_positions)<0:raise ValueError('Invalid position counts')
    if l.positions:raise ValueError('One position per research book')
    return _size_plan(c,l,side,atr,advisory,spread_cap_pips,TRIAL_RISK,TRIAL_CAPS)

def _size_plan(c,l,side,atr,advisory,spread_cap_pips,risk_table,cap_table):
    if l.equity<=l.daily_start*.97 or l.equity<=l.high_water*.92:raise ValueError("Loss limit")
    if type(l.min_minutes_between_trades) is not int or not 30<=l.min_minutes_between_trades<=1440:raise ValueError("Invalid trade cooldown")
    if l.positions>=3 or l.symbol_positions or l.minutes_since_trade<l.min_minutes_between_trades:raise ValueError("Position or cooldown limit")
    positive(advisory)
    if advisory>5:raise ValueError("Invalid advisory")
    pip=.01 if c.symbol.endswith("JPY") else .0001
    if (c.ask-c.bid)/pip>spread_cap_pips:raise ValueError("Spread limit")
    price=c.ask if side=="BUY" else c.bid
    distance=max(1.8*atr,c.stop_distance+5*c.tick+c.ask-c.bid)
    d=Decimal(str(c.tick));p=Decimal(str(price))
    ticks=(Decimal(str(distance))/d).to_integral_value(rounding="ROUND_CEILING")
    sl=float(p-ticks*d if side=="BUY" else p+ticks*d)
    tp_ticks=max(ticks*Decimal("1.3"),Decimal(str(2.7*atr))/d).to_integral_value(rounding="ROUND_CEILING")
    tp=float(p+tp_ticks*d if side=="BUY" else p-tp_ticks*d)
    positive(sl);positive(tp)
    risklot=float(ticks*d)*c.size*c.quote_to_jpy
    notional=c.size*price*c.quote_to_jpy
    risk=max(0,min(l.equity*risk_table[c.symbol],l.equity*l.risk_cap,l.equity*.03-l.stop_risk))
    cap=min(cap_table[c.symbol],advisory,l.leverage_cap,5)
    raw=max(0,min(risk/risklot,l.equity*cap/notional,(l.equity*min(5,l.leverage_cap)-l.gross)/notional,(l.equity*l.currency_cap-l.currency_gross)/notional,l.actual_free*.5/c.margin_per_lot_jpy,l.virtual_free*.5/c.margin_per_lot_jpy,c.max_lot))
    step=Decimal(str(c.lot_step))
    lots=float((Decimal(str(raw))/step).to_integral_value(rounding=ROUND_FLOOR)*step)
    if lots<c.min_lot:raise ValueError("Below minimum lot")
    return dict(symbol=c.symbol,side=side,lots=lots,sl=sl,tp=tp,planned_loss_jpy=lots*risklot,margin_jpy=lots*c.margin_per_lot_jpy,notional_jpy=lots*notional,leverage=lots*notional/l.equity,execution_enabled=False)

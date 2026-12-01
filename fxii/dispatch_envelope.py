"""Bounded quote-movement allowances for the unchanged demo Executor 1.020.
Nominal SL, TP, lots and ranking remain unchanged; only wire money ceilings differ.
"""
import math
from .execution_plan import positive,nonnegative,TRIAL_RISK,TRIAL_CAPS

PRICE_POINTS=5
CONVERSION_BUFFER=.0002
# Executor admits loss/gross <= sent ceiling + .01. Reserve two cents at hard caps.
CAP_GUARD=.02

def envelope(c,r,side,risk_cap,gross_cap,swap_reserve=0):
    if side not in ('BUY','SELL'):raise ValueError('Invalid dispatch direction')
    for v in (c.tick,c.size,c.quote_to_jpy,r['lots'],r['sl'],r['tp'],r['planned_loss_jpy'],risk_cap,gross_cap):positive(v)
    nonnegative(swap_reserve)
    price=c.ask if side=='BUY' else c.bid
    unit=c.size*r['lots']*c.quote_to_jpy
    sign=1 if side=='BUY' else -1
    if sign*(price-r['sl'])<=0 or sign*(r['tp']-price)<=0:raise ValueError('Invalid dispatch stops')
    nominal_loss=abs(price-r['sl'])*unit
    nominal_gross=price*unit
    if not math.isclose(nominal_loss,r['planned_loss_jpy'],abs_tol=1e-6):raise ValueError('Dispatch loss mismatch')
    delta=PRICE_POINTS*c.tick
    conversion_high=c.quote_to_jpy*(1+CONVERSION_BUFFER if c.symbol=='AUDUSD' else 1)
    unit_high=c.size*r['lots']*conversion_high
    loss_limit=min((abs(price-r['sl'])+delta)*unit_high,risk_cap-swap_reserve-CAP_GUARD)
    gross_limit=min((price+delta)*unit_high,gross_cap-CAP_GUARD)
    if loss_limit<nominal_loss-1e-8 or gross_limit<nominal_gross-1e-8:raise ValueError('No dispatch headroom within risk or leverage cap')
    return dict(schema='bounded_v1',entry=price,conversion=c.quote_to_jpy,price_points=PRICE_POINTS,
                conversion_high=conversion_high,nominal_loss_jpy=nominal_loss,nominal_notional_jpy=nominal_gross,
                loss_limit_jpy=loss_limit,notional_limit_jpy=gross_limit,risk_cap_jpy=risk_cap,
                gross_cap_jpy=gross_cap,negative_swap_reserve_jpy=swap_reserve)

def wire_limits(symbol,payload):
    b=payload.get('dispatch_envelope')
    if not isinstance(b,dict) or b.get('schema')!='bounded_v1':raise ValueError('Bounded dispatch envelope required')
    eq=positive(payload['equity']);loss=positive(payload['loss']);gross=positive(payload['notional'])
    risk=positive(b['risk_cap_jpy']);cap=positive(b['gross_cap_jpy'])
    reserve=nonnegative(b['negative_swap_reserve_jpy'])
    a=positive(b['loss_limit_jpy']);n=positive(b['notional_limit_jpy'])
    if eq>150000 or risk>eq*TRIAL_RISK[symbol]+1e-8 or cap>eq*TRIAL_CAPS[symbol]+1e-8:raise ValueError('Envelope exceeds executor caps')
    if not math.isclose(loss,b['nominal_loss_jpy'],abs_tol=1e-6) or not math.isclose(gross,b['nominal_notional_jpy'],abs_tol=1e-6):raise ValueError('Envelope nominal mismatch')
    if a+1e-8<loss or n+1e-8<gross or a+reserve+.01>risk+1e-8 or n+.01>cap+1e-8:raise ValueError('Envelope exceeds authorized headroom')
    return a,n

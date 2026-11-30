"""Uncalibrated scenario ranking, not a forecast or realized return."""
import math
from .execution_plan import positive,nonnegative

SWAP_WEIGHT=3.0

def estimate(c,r,side,confidence,carry,days):
    if side not in ('BUY','SELL') or type(confidence) not in (float,int) or not .65<=confidence<=1:
        raise ValueError('Invalid ranking confidence')
    if type(days)!=int or not 1<=days<=30:raise ValueError('Invalid carry horizon')
    if not carry.get('verified') or carry.get('zero_unverified') or carry.get('currency')!='JPY':
        raise ValueError('Carry unknown')
    daily=carry['buy_per_lot_day' if side=='BUY' else 'sell_per_lot_day']
    if type(daily) not in (int,float) or not math.isfinite(daily):raise ValueError('Invalid carry')
    return scenario(c,r,side,confidence,daily*r['lots']*days,days)

def scenario(c,r,side,confidence,swap,days):
    """Pure scenario; callers must provide explicit carry basis. No order IO."""
    if side not in ('BUY','SELL') or type(confidence) not in (float,int) or not .65<=confidence<=1:
        raise ValueError('Invalid ranking confidence')
    if type(days)!=int or not 1<=days<=30:raise ValueError('Invalid carry horizon')
    if swap is not None and (type(swap) not in (float,int) or not math.isfinite(swap)):
        raise ValueError('Invalid scenario swap')
    # TP/SL distances measured from executable entry already include entry spread.
    # Do not deduct the same spread again; commissions and slippage are not verified.
    price=c.ask if side=='BUY' else c.bid
    unit=c.size*r['lots']*c.quote_to_jpy
    gain=positive((r['tp']-price)*unit if side=='BUY' else (price-r['tp'])*unit)
    loss=positive(r['planned_loss_jpy'])
    # Shrink model confidence toward 0.5. This is a hypothetical probability,
    # not a calibrated hit rate; the two-outcome model ignores intermediate exits.
    p=.5+(confidence-.5)*.5
    fx=p*gain-(1-p)*loss
    ev=fx+swap if swap is not None else None
    score=fx+SWAP_WEIGHT*swap if swap is not None else fx
    if not all(math.isfinite(v) for v in (gain,loss,fx,score)) or (ev is not None and not math.isfinite(ev)):raise ValueError('Nonfinite ranking')
    return dict(probability_proxy=p,confidence=confidence,tp_gain_jpy=gain,sl_loss_jpy=loss,
                fx_scenario_jpy=fx,swap_jpy=swap,days=days,expected_jpy=ev,score_jpy=score,
                swap_weight=SWAP_WEIGHT,return_pct=100*ev/r['equity'] if 'equity' in r and ev is not None else None)

def ordered(candidates):
    # Stable lexical tie-break only after score, unweighted scenario and carry.
    if any(x.get('swap_jpy') is None for x in candidates):
        if not all(x.get('swap_jpy') is None and x.get('expected_jpy') is None for x in candidates):
            raise ValueError('Mixed ranking bases')
        return sorted(candidates,key=lambda x:(-x['score_jpy'],x['symbol']))
    return sorted(candidates,key=lambda x:(-x['score_jpy'],-x['expected_jpy'],-x['swap_jpy'],x['symbol']))

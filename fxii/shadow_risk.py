"""Read-only risk preview. No order or bridge command path."""
import math
from decimal import Decimal,ROUND_FLOOR
from .units import contract
CAP={'USDJPY':3,'MXNJPY':1,'AUDJPY':2}
RISK={'USDJPY':1,'MXNJPY':.5,'AUDJPY':1}

def exposure(positions,quotes):
    net={};gross_by_currency={};gross=0;loss=0
    for p in positions:
        s=p['symbol'];q=quotes[s];size,_=contract(q)
        units=size*p['lots'];mid=(q['bid']+q['ask'])/2
        if p['side'] not in ('BUY','SELL') or not math.isfinite(units) or units<=0 or p['sl']<=0:raise ValueError('Invalid or unprotected position')
        sign=1 if p['side']=='BUY' else -1
        base=s[:3];notional=units*mid
        net[base]=net.get(base,0)+sign*notional
        net['JPY']=net.get('JPY',0)-sign*notional
        for cur in (base,'JPY'):gross_by_currency[cur]=gross_by_currency.get(cur,0)+notional
        gross+=notional
        mark=q['bid'] if sign==1 else q['ask']
        loss+=max(0,sign*(mark-p['sl']))*units
    return dict(net_jpy=net,gross_by_currency_jpy=gross_by_currency,gross_jpy=gross,stop_risk_jpy=loss)

def preview(q,atr,side,equity,settings,used,actual_free,market,requested=None):
    s=q['symbol'];size,point=contract(q)
    if side not in ('BUY','SELL') or market!='open':raise ValueError('No new position preview in current state')
    if not all(math.isfinite(v) and v>0 for v in (equity,atr,actual_free,q['lot_step'],q['min_lot'],q['max_lot'])):raise ValueError('Invalid risk inputs')
    if q['age_seconds']>35 or q['quote_age_seconds']>120:raise ValueError('Stale quote')
    if q['spread_pips']>settings.max_spread_pips:raise ValueError('Spread exceeds cap')
    price=q['ask'] if side=='BUY' else q['bid']
    distance=max(atr*settings.stop_atr_multiplier,(q['stop_level']+5)*point+q['ask']-q['bid'])
    sl=round(price-distance if side=='BUY' else price+distance,q['digits'])
    distance=abs(price-sl)
    if distance<=0 or sl<=0:raise ValueError('Invalid stop')
    lev=min(CAP[s],settings.portfolio_leverage_cap,requested if requested is not None else 1.0)
    if not math.isfinite(lev) or lev<=0:raise ValueError('Invalid requested leverage')
    perlot=size*price;risklot=size*distance
    risk=max(0,min(equity*min(RISK[s],settings.risk_per_trade_pct,settings.max_risk_per_trade_pct)/100,equity*.03-used['stop_risk_jpy']))
    # Reserve full notional against actual and virtual free capital until broker margin verified.
    notional=max(0,min(equity*lev,equity*settings.portfolio_leverage_cap-used['gross_jpy'],actual_free,equity-used['gross_jpy']))
    raw=min(risk/risklot,notional/perlot,q['max_lot'])
    step=Decimal(str(q['lot_step']))
    lots=float((Decimal(str(raw))/step).to_integral_value(rounding=ROUND_FLOOR)*step)
    if lots<q['min_lot']:raise ValueError('Below minimum lot; no rounding up')
    return dict(lots=lots,sl=sl,planned_loss_jpy=lots*risklot,notional_jpy=lots*perlot,leverage=lots*perlot/equity,execution_enabled=False,margin_policy='full_notional_reserve',requested_leverage=requested)

def report(store,bridges,primary,pairs,settings,market):
    out=dict(capital=settings.virtual_capital_jpy,execution_enabled=False,comparison=[],exposure=None)
    if not primary:return out
    try:
        quotes={s:b.snapshot() for s,b in bridges.items()}
        if any(not p['ready'] for p in pairs.values()):raise ValueError('Incomplete portfolio evidence')
        if any(not q or q['account']!=primary['account'] or q['server']!=primary['server'] or q['age_seconds']>35 or q['quote_age_seconds']>120 for q in quotes.values()):raise ValueError('Portfolio snapshots stale or mismatched')
        positions=[pos for p in pairs.values() for pos in p['positions']]
        used=exposure(positions,quotes);out['exposure']=used
        # Baseline explicitly anchored to first preview, not historical demo trades.
        key='shadow_baseline_v1:'+str(primary['account'])+':'+primary['server']
        start=store.get(key)
        if start is None:raise ValueError('Virtual baseline not initialized')
        import json
        base=json.loads(start)
        with store.connect() as db:
            realized=db.execute('SELECT COALESCE(SUM(net),0) FROM pair_trades WHERE account=? AND server=? AND close_time>?',(primary['account'],primary['server'],base['broker_epoch'])).fetchone()[0]
        floating=sum(p['pnl']+p['swap'] for p in positions)
        for cap in dict.fromkeys([settings.virtual_capital_jpy,150000,100000]):
            equity=cap+realized+floating
            r=dict(capital=cap,equity=equity,realized=realized,floating=floating,pairs={})
            for s,p in pairs.items():
                side=(p.get('technical') or {}).get('signal','HOLD')
                try:
                    if positions:raise ValueError('Existing positions: preview only after flat baseline')
                    import time
                    tech=p.get('technical') or {};fund=p.get('fundamental') or {}
                    if time.time()-tech.get('at',0)>7200 or time.time()-fund.get('at',0)>7200 or fund.get('signal')!=side or min(tech.get('confidence',0),fund.get('confidence',0))<settings.min_confidence:raise ValueError('Fresh aligned decisions required')
                    if side not in ('BUY','SELL'):raise ValueError('HOLD: no entry')
                    if tech.get('suggested_leverage') is None:raise ValueError('Advisory leverage not yet available')
                    r['pairs'][s]=preview(quotes[s],p['frames']['H1']['atr'],side,equity,settings,used,primary['free_margin'],market,tech.get('suggested_leverage'))
                except (ValueError,KeyError,TypeError) as ex:r['pairs'][s]={'blocked':str(ex)}
            out['comparison'].append(r)
    except (ValueError,KeyError,TypeError,OSError) as ex:out['blocked']=str(ex)
    return out

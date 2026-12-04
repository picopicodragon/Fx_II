"""Optional closed higher-timeframe research evidence, never a core feed gate."""
import math,time
from datetime import datetime,timezone,timedelta
from .monitor import metrics,FRAMES

LONG=('W1','MN1')

def period_key(tf,t):
    d=datetime.fromtimestamp(t,timezone.utc).date()
    if tf=='MN1':return d.year*12+d.month-1
    if tf=='W1':
        # Broker Sunday-open weekly candles belong to the following Monday week.
        if d.weekday()==6:d+=timedelta(days=1)
        return (d.toordinal()-d.weekday())//7
    raise ValueError('Unknown long frame')

def last_complete(tf,bars,broker_now):
    if len(bars)<65:return False
    if any(b['t']>=broker_now for b in bars):return False
    keys=[period_key(tf,b['t']) for b in bars]
    return keys[-1]==period_key(tf,broker_now)-1 and all(b-a==1 for a,b in zip(keys,keys[1:]))

def changes(bars,m):
    if len(bars)<66:return {}
    prev=metrics(bars[:-1]);a=m['atr']
    if not math.isfinite(a) or a<=0:return {}
    width=m['bb_upper']-m['bb_lower'];old=prev['bb_upper']-prev['bb_lower']
    return dict(ema20_slope_atr=round((m['ema20']-prev['ema20'])/a,4),
                ema50_slope_atr=round((m['ema50']-prev['ema50'])/a,4),
                macd_hist_change_atr=round(((m['macd']-m['macd_signal'])-(prev['macd']-prev['macd_signal']))/a,4),
                rsi_change=round(m['rsi']-prev['rsi'],2),
                band_width_ratio=round(width/old,4) if old>0 else None,
                support_distance_atr=round((m['close']-m['support'])/a,3),
                resistance_distance_atr=round((m['resistance']-m['close'])/a,3))

def enrich(bridge,primary,frames,offset,now):
    long_status={tf:'unavailable' for tf in LONG};extra={}
    try:
        q=bridge.snapshot()
        if not q or (q['account'],q['server'])!=(primary['account'],primary['server']) or offset not in (7200,10800) or not 0<=q['age_seconds']<=35 or not 0<=q['quote_age_seconds']<=120 or abs(q['epoch']-offset-now)>120:return extra,long_status
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError):return extra,long_status
    for tf in (*FRAMES,*LONG):
        try:
            path=bridge.path/f'bars_{tf}.csv'
            if not 0<=time.time()-path.stat().st_mtime<=180:continue
            bars=bridge.bars(tf)
            if tf in LONG:
                if not last_complete(tf,bars,q['epoch']):continue
                m=metrics(bars)
                extra[tf]=dict(m,t=m['t']-offset,broker_open_epoch=m['t'],time_basis='UTC epoch (current broker offset estimate)',closed_period=True,**changes(bars,m))
                long_status[tf]='confirmed_closed'
            elif tf in frames and bars and bars[-1]['t']==frames[tf]['broker_open_epoch']:
                extra[tf]=dict(frames[tf],**changes(bars,frames[tf]))
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError):continue
    return extra,long_status

def currency_evidence(pairs,market_inputs,coverage):
    # Count real submitted evidence; no fabricated macro values, no claim of a
    # tradeable currency index. Relative pair moves remain technical context.
    macro=market_inputs.get('macro',[])
    return {cur:dict(covered_pairs=[s for s in pairs if cur in (s[:3],s[3:])],
                     direct_headline_count=max([coverage.get(s,{}).get('base_count' if s[:3]==cur else 'quote_count',0) for s in pairs if cur in (s[:3],s[3:])] or [0]),
                     observed_macro_count=sum(x.get('currency')==cur for x in macro),
                     observed_surprise_count=sum(x.get('currency')==cur and x.get('surprise') is not None for x in macro))
            for cur in ('USD','JPY','AUD','MXN')}

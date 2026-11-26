"""Closed-candle indicators, state transitions and conservative carry scenarios."""
import math
from .indicators import ema,rsi,atr

FRAMES={'M5':300,'M15':900,'H1':3600,'H4':14400,'D1':86400}

def metrics(bars):
    if len(bars)<65: raise ValueError('Need 65 closed bars')
    c=[b['c'] for b in bars]
    m=[ema(c[:i],12)-ema(c[:i],26) for i in range(26,len(c)+1)]
    mid=sum(c[-20:])/20
    sd=math.sqrt(sum((x-mid)**2 for x in c[-20:])/20)
    tr=[]; plus=[]; minus=[]
    for a,b in zip(bars,bars[1:]):
        up=b['h']-a['h']; dn=a['l']-b['l']
        tr.append(max(b['h']-b['l'],abs(b['h']-a['c']),abs(b['l']-a['c'])))
        plus.append(up if up>max(dn,0) else 0)
        minus.append(dn if dn>max(up,0) else 0)
    def smooth(x):
        v=sum(x[:14]); out=[v]
        for n in x[14:]: v=v-v/14+n; out.append(v)
        return out
    dx=[100*abs(p-n)/(p+n) if p+n else 0 for p,n,t in zip(smooth(plus),smooth(minus),smooth(tr))]
    adx=smooth(dx)[-1]/14
    return dict(t=bars[-1]['t'],close=c[-1],ema20=ema(c,20),ema50=ema(c,50),rsi=rsi(c),macd=m[-1],macd_signal=ema(m,9),bb_middle=mid,bb_upper=mid+2*sd,bb_lower=mid-2*sd,atr=atr(bars),atr_ratio=atr(bars)/max(atr(bars[:-10]),1e-9),adx=adx,support=min(b['l'] for b in bars[-21:-1]),resistance=max(b['h'] for b in bars[-21:-1]),change_pct=100*(c[-1]/c[-2]-1))

def states(m,previous=None):
    p=previous or {}
    def band(v,lo,hi,h=0):
        return 'LOW' if v<lo else 'HIGH' if v>hi else 'MID'
    r=m['rsi']; old=p.get('rsi')
    rs='HIGH' if r>=70 or old=='HIGH' and r>67 else 'LOW' if r<=30 or old=='LOW' and r<33 else 'MID'
    return dict(ema='UP' if m['ema20']>m['ema50'] else 'DOWN',rsi=rs,macd='UP' if m['macd']>m['macd_signal'] else 'DOWN',bb='HIGH' if m['close']>m['bb_upper'] else 'LOW' if m['close']<m['bb_lower'] else 'MID',atr='HIGH' if m['atr_ratio']>1.5 else 'MID',adx='HIGH' if m['adx']>=25 else 'MID',breakout='HIGH' if m['close']>m['resistance'] else 'LOW' if m['close']<m['support'] else 'MID',change=band(m['change_pct'],-.2,.2))

def transitions(old,new):
    return [dict(indicator=k,before=old[k],after=v) for k,v in new.items() if k in old and old[k]!=v]

def carry(s):
    """Convert supported daily swap units; incomplete or invalid feeds fail closed."""
    def reject(reason):
        return {'verified':False,'reason':reason}
    def number(key,positive=False):
        v=s.get(key)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or (positive and v<=0):
            raise ValueError(key)
        return v
    if not isinstance(s,dict):return reject('Missing swap snapshot')
    kind=s.get('swap_type')
    currency=s.get('currency')
    if isinstance(kind,bool) or kind not in (0,1,2,3):return reject('Unsupported swap unit')
    if kind==2:return reject('Annual-interest swap requires verified broker day basis and contract size')
    if not isinstance(currency,str) or not currency:return reject('Missing account currency')
    try:
        long=number('swap_long'); short=number('swap_short')
        if kind==0:
            factor=number('tick_value',True)/number('tick_size',True)
            buy=long*factor; sell=short*factor
        elif kind==1:
            if currency!='JPY' or s.get('symbol')!='USDJPY':return reject('Unsupported base currency conversion')
            bid=number('bid',True); ask=number('ask',True)
            if ask<bid:return reject('Invalid conversion quote')
            buy=long*(bid if long>=0 else ask)
            sell=short*(bid if short>=0 else ask)
        else:
            if currency!='JPY':return reject('Unsupported margin currency conversion')
            buy=long; sell=short
        if not all(math.isfinite(v) for v in (buy,sell)):return reject('Nonfinite converted swap')
        return {'verified':True,'currency':currency,'buy_per_lot_day':buy,'sell_per_lot_day':sell}
    except (ValueError,TypeError,OverflowError,ZeroDivisionError):
        return reject('Missing or invalid swap conversion data')

def live_state(price,anchor,m,threshold):
    change=100*(price/anchor-1) if anchor>0 else 0
    return {'rapid':'HIGH' if change>=threshold else 'LOW' if change<=-threshold else 'MID',
            'breakout':'HIGH' if price>m['resistance'] else 'LOW' if price<m['support'] else 'MID'}

def trailing_stop(s,p,atr,multiplier):
    # Only tighten an existing protective stop. Never increase risk.
    distance=max(atr*multiplier,(s['stop_level']+5)*s['point'])
    buy=p['side']=='BUY'
    target=round(s['bid']-distance if buy else s['ask']+distance,s['digits'])
    if p['sl']<=0:return None
    if buy and target>max(p['sl'],p['price']) and target<s['bid']:return target
    if not buy and target<min(p['sl'],p['price']) and target>s['ask']:return target
    return None

def indicator_series(bars):
    """Use identical engine calculation and warm-up for every plotted observation."""
    return [metrics(bars[:i]) if i>=65 else None for i in range(1,len(bars)+1)]

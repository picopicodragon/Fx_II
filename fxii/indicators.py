"""Closed-bar-only technical features, no external TA package."""
from __future__ import annotations
import math


def ema(values, period):
    if len(values)<period:return None
    x=sum(values[:period])/period
    for v in values[period:]:x=(v-x)*(2/(period+1))+x
    return x


def rsi(values, period=14):
    if len(values)<=period:return None
    changes=[values[i]-values[i-1] for i in range(1,len(values))]
    g=sum(max(0,x) for x in changes[:period])/period
    l=sum(max(0,-x) for x in changes[:period])/period
    for x in changes[period:]:
        g=(g*(period-1)+max(0,x))/period
        l=(l*(period-1)+max(0,-x))/period
    if l==0:return 100.0 if g>0 else 50.0
    return 100-100/(1+g/l)


def atr(bars, period=14):
    if len(bars)<=period:return None
    trs=[]
    for i in range(1,len(bars)):
        b=bars[i]; prev=bars[i-1]['c']
        trs.append(max(b['h']-b['l'],abs(b['h']-prev),abs(b['l']-prev)))
    x=sum(trs[:period])/period
    for y in trs[period:]:x=(x*(period-1)+y)/period
    return x


def features(h1,h4,d1):
    if min(len(h1),len(h4),len(d1)) < 65:raise ValueError('Need at least 65 closed candles on H1, H4, D1')
    def one(data):
        c=[x['c'] for x in data]
        return dict(close=round(c[-1],5), ema20=round(ema(c,20),5),ema50=round(ema(c,50),5),rsi14=round(rsi(c),2),atr14=round(atr(data),5),latest_closed=int(data[-1]['t']))
    a,b,c=one(h1),one(h4),one(d1)
    if a['atr14']<=0:raise ValueError('ATR is zero')
    trend='UP' if a['ema20']>a['ema50'] and b['ema20']>b['ema50'] else ('DOWN' if a['ema20']<a['ema50'] and b['ema20']<b['ema50'] else 'MIXED')
    return dict(H1=a,H4=b,D1=c,trend=trend)

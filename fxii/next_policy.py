"""Observation-only scheduling and time-domain helpers."""
import time
from .monitor import FRAMES

def utc_evidence(frames,offset,now):
    if offset is None:raise ValueError('Fresh MT4 clock offset required')
    out={}
    for tf,m in frames.items():
        t=m['t']-offset
        # MT4 timestamp denotes candle OPEN, not close.
        if t+FRAMES[tf]>now+120:raise ValueError('Closed candle appears in future: '+tf)
        out[tf]=dict(m,t=t,time_basis='UTC epoch',broker_open_epoch=m['t'])
    return out

def meaningful(triggers):
    return [e for e in triggers if e.get('frame') in ('NEWS','SWAP','LIVE','H1','H4','D1') or
            (e.get('frame')=='M15' and e.get('indicator') in ('ema','breakout','atr'))]

def cooldown(settings,triggers):
    urgent=any(e.get('frame')=='LIVE' and e.get('indicator')=='rapid' and e.get('after') in ('HIGH','LOW') for e in triggers)
    return max(settings.ai_cooldown_minutes,15 if urgent else 60)*60

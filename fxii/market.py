"""Expected Rakuten session (not proof of exchange/broker availability).
All results are observation-only. Explicit exceptional closures can be supplied locally.
"""
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import json
JST=ZoneInfo('Asia/Tokyo')
NY=ZoneInfo('America/New_York')

def session(now,closures=()):
    d=datetime.fromtimestamp(now,JST);m=d.hour*60+d.minute;w=d.weekday()
    summer=bool(d.astimezone(NY).dst())
    end=355 if summer else 415
    start=end+15
    for c in closures:
        if c['start']<=now<c['end']:return 'special_closed'
    if w==6 or (w==5 and m>=end):return 'weekend'
    if w==0:
        if m<390:return 'weekend'
        if m<420:return 'preopen'
        if m<450:return 'reopen'
        return 'open'
    if w==5 and m>=end-30:return 'closing'
    if 1<=w<=4:
        if end<=m<start:return 'maintenance'
        if start<=m<start+30:return 'reopen'
    return 'open'

def market_state(store,now):
    try:closures=json.loads(store.get('market_closures_v1','[]'))
    except (ValueError,TypeError):return 'unknown'
    try:return session(now,closures)
    except (ValueError,TypeError,KeyError):return 'unknown'

def trading(mode):return mode in ('open','closing','reopen')

def reason(state,now,mode):
    from .fundamental import COOLDOWN,EVENT_AGE,EVENT_LIMIT,bucket
    if now-state.get('last_attempt',0)<COOLDOWN:return None
    if trading(mode) and state.get('slot')!=bucket(now):return 'periodic'
    if mode=='preopen' and state.get('preopen_day')!=datetime.fromtimestamp(now,JST).date().isoformat():return 'preopen'
    if not trading(mode) and now-state.get('last_attempt',0)>=43200:return 'closed_periodic'
    day=datetime.fromtimestamp(now,JST).date().isoformat()
    count=state.get('event_count',0) if state.get('event_day')==day else 0
    if count< (EVENT_LIMIT if trading(mode) else 2) and any(0<=now-a['at']<=EVENT_AGE for a in state.get('pending',{}).values()):return 'event'
    return None

def record_health(store,pairs,mode,now):
    old=json.loads(store.get('pair_health_v1','{}'));out={}
    for s,p in pairs.items():
        status='ready' if p['ready'] else 'scheduled_closed' if not trading(mode) and mode!='unknown' else 'unavailable'
        before=old.get(s,{})
        since=before.get('since',now) if before.get('status')==status else now
        x=dict(status=status,since=since,age_seconds=p.get('quote_age_seconds'),error=p.get('error'))
        # Log brief observed feed interruptions separately from delayed alerts.
        # An unavailable observation is not proof of a network disconnect.
        if status=='unavailable' and before.get('status')=='ready':
            store.event('INFO','observation_gap',s+': observation unavailable; '+str(p.get('error') or 'reason unknown')[:200])
        elif status=='ready' and before.get('status')=='unavailable':
            duration=max(0,now-before.get('since',now))
            store.event('INFO','observation_gap',f'{s}: observation restored; observed duration {duration:.0f}s')
        if status=='unavailable' and now-since>=180 and not before.get('alerted'):
            store.event('WARN','feed_health',s+': quote or observer unavailable');x['alerted']=True
        elif status=='unavailable':x['alerted']=before.get('alerted',False)
        elif status=='ready' and before.get('alerted'):
            store.event('INFO','feed_recovered',s+': observation restored')
        out[s]=x
    store.set('pair_health_v1',json.dumps(out));return out

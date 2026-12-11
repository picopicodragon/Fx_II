"""Read-only official BLS iCalendar events. Unknown times are not guessed."""
import time,json,urllib.request,os
from pathlib import Path
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
URL='https://www.bls.gov/schedule/news_release/bls.ics'

def parse_ics(text):
    import re
    text=re.sub(r'\r?\n[ \t]','',text)
    out=[]
    for part in text.split('BEGIN:VEVENT')[1:]:
        fields={}
        for line in part.split('END:VEVENT')[0].splitlines():
            if ':' in line:
                key,value=line.split(':',1);fields[key]=value
        if any(k.startswith(('RRULE','RECURRENCE-ID')) for k in fields):continue
        dt=next(((k,v) for k,v in fields.items() if k.startswith('DTSTART')),None)
        if not dt or not fields.get('SUMMARY') or fields.get('STATUS')=='CANCELLED':continue
        k,v=dt
        try:
            if v.endswith('Z'):d=datetime.strptime(v,'%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
            elif 'TZID=America/New_York' in k or 'TZID=US/Eastern' in k:d=datetime.strptime(v,'%Y%m%dT%H%M%S').replace(tzinfo=ZoneInfo('America/New_York'))
            else:continue
        except ValueError:continue
        out.append(dict(at=d.timestamp(),title=fields['SUMMARY'][:200],source='BLS',currencies=['USD','JPY','MXN','AUD']))
    return sorted(out,key=lambda x:x['at'])

def local_calendar(now):
    """Optional operator-provided official ICS; no alternate network route."""
    raw=os.environ.get('FXII_BLS_ICS_FILE','')
    if not raw or os.environ.get('FXII_BLS_ICS_PERMISSION')!='1':return None
    path=Path(raw)
    if not path.is_absolute() or raw.startswith(('\\\\','//')) or path.suffix.lower()!='.ics':raise ValueError('Local ICS path required')
    age=now-path.stat().st_mtime
    if not 0<=age<=86400:raise ValueError('Local calendar stale')
    with path.open('rb') as fh:data=fh.read(1000001)
    if len(data)>1000000:raise ValueError('Oversize calendar')
    txt=data.decode('utf-8-sig')
    if 'BEGIN:VCALENDAR' not in txt or 'END:VCALENDAR' not in txt:raise ValueError('Invalid calendar')
    events=[e for e in parse_ics(txt) if now-86400<=e['at']<=now+90*86400]
    if not events:raise ValueError('No current timed events')
    return dict(events=events,source='operator_supplied_BLS_ICS',source_mtime=now-age)

def update(store,now=None):
    from .news import ApprovedRedirect
    now=time.time() if now is None else now
    old=json.loads(store.get('economic_calendar_v1','{}'))
    delay=21600 if not old.get('error') else 21600 if old.get('http_status') in (401,403,429,451) else 900
    if now-old.get('attempt',0)<delay:
        try:
            local=local_calendar(now)
            if local and local['source_mtime']>old.get('success',0):
                old.update(**local,success=local['source_mtime'],local_error=None)
                store.set('economic_calendar_v1',json.dumps(old))
        except (OSError,ValueError,TypeError,ArithmeticError):pass
        return old
    old['attempt']=now
    try:
        req=urllib.request.Request(URL,headers={'User-Agent':'Fx_II-Demo-Research/0.1'})
        with urllib.request.build_opener(ApprovedRedirect()).open(req,timeout=8) as r:raw=r.read(1000001)
        if len(raw)>1000000:raise ValueError('Oversize calendar')
        events=parse_ics(raw.decode('utf-8-sig'))
        if not events:raise ValueError('No timed calendar events')
        old.update(success=now,events=[e for e in events if now-86400<=e['at']<=now+90*86400],error=None,http_status=None,source='BLS_HTTPS',source_mtime=None,local_error=None)
    except Exception as ex:
        old['error']=type(ex).__name__;old['http_status']=getattr(ex,'code',None)
        try:
            local=local_calendar(now)
            if local:old.update(**local,success=local['source_mtime'],local_error=None)
        except (OSError,ValueError,TypeError,ArithmeticError) as err:old['local_error']=type(err).__name__
    store.set('economic_calendar_v1',json.dumps(old));return old

def upcoming(store,now=None):
    now=time.time() if now is None else now
    x=json.loads(store.get('economic_calendar_v1','{}'))
    b=json.loads(store.get('economic_calendar_bea_v1','{}'))
    from .config import home
    extra=supplied_calendars(home(),now)
    events=[e for p in (x,b,*extra.values()) if now-p.get('success',0)<=86400 for e in p.get('events',[]) if now<=e['at']<=now+7*86400]
    events=sorted({(e['source'],e['title'],e['at']):e for e in events}.values(),key=lambda e:e['at'])
    return dict(coverage_complete=False,coverage_note='Partial sources; unsupported releases are unknown, not empty',attempt=x.get('attempt'),success=x.get('success'),error=x.get('error'),http_status=x.get('http_status'),source=x.get('source'),local_error=x.get('local_error'),stale=now-x.get('success',0)>86400,events=events[:20],providers={'BLS':{k:x.get(k) for k in ('attempt','success','error','http_status')},'BEA':{k:b.get(k) for k in ('attempt','success','error','http_status')},**{name:{k:p.get(k) for k in ('success','error')} for name,p in extra.items()}})

BEA_URL='https://apps.bea.gov/API/signup/release_dates.json'
def bea_events(payload,now):
    result={}
    for title,body in payload.items():
        if not isinstance(title,str) or not isinstance(body,dict):continue
        for raw in body.get('release_dates',[]):
            try:
                d=datetime.fromisoformat(raw)
                if d.tzinfo is None:continue
                at=d.timestamp()
            except (ValueError,TypeError):continue
            if now-86400<=at<=now+90*86400:
                result[(title,at)]=dict(at=at,title=title[:200],source='BEA',currencies=['USD','JPY','MXN','AUD'])
    return sorted(result.values(),key=lambda x:x['at'])

def update_bea(store,now):
    """Independent provider status; never pretend BEA replaces missing BLS releases."""
    old=json.loads(store.get('economic_calendar_bea_v1','{}'))
    if now-old.get('attempt',0)<21600:return old
    old['attempt']=now
    try:
        from .polymarket import NoRedirect
        req=urllib.request.Request(BEA_URL,headers={'User-Agent':'Fx_II-Demo-Research/0.1'})
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as response:raw=response.read(1000001)
        if len(raw)>1000000:raise ValueError('Oversize BEA calendar')
        events=bea_events(json.loads(raw),now)
        if not events:raise ValueError('No current BEA releases')
        old.update(success=now,events=events,error=None,http_status=None)
    except Exception as exc:old.update(error=type(exc).__name__,http_status=getattr(exc,'code',None))
    store.set('economic_calendar_bea_v1',json.dumps(old))
    return old

def supplied_calendars(root,now):
    """Explicitly opted-in, operator supplied official event files; never infer release time."""
    import csv
    root=Path(root)
    result={};sources={'FRB':'USD','BOJ':'JPY','STAT_JP':'JPY','RBA':'AUD','ABS':'AUD','BANXICO':'MXN','INEGI':'MXN'}
    for source,currency in sources.items():
        path=root/'calendar'/ (source+'.csv')
        if not path.is_file():continue
        try:
            age=now-path.stat().st_mtime
            if not 0<=age<=86400 or path.stat().st_size>1000000:raise ValueError('stale or oversize')
            events=[]
            with path.open(encoding='utf-8-sig',newline='') as f:
                for row in csv.DictReader(f):
                    if row['permission']!='confirmed':raise ValueError('permission')
                    d=datetime.fromisoformat(row['at'])
                    if d.tzinfo is None:raise ValueError('timezone')
                    if now-86400<=d.timestamp()<=now+90*86400:
                        events.append(dict(at=d.timestamp(),title=row['title'][:200],source=source,currencies=[currency]))
            result[source]=dict(success=now-age,events=events)
        except (OSError,ValueError,KeyError,TypeError) as exc:result[source]=dict(error=type(exc).__name__,events=[])
    return result

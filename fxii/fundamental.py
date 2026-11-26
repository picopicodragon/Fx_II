"""Persistent news-event scheduler; keyword classification is heuristic, not a trade signal."""
import hashlib
import re
import json
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

PERIOD=7200
POLL=300
COOLDOWN=900
MAX_AGE=7200
EVENT_AGE=7200
EVENT_LIMIT=8
JST=ZoneInfo('Asia/Tokyo')
RULES=(
 ('mexico_australia',r'\b(?:banxico|bank of mexico|rba|reserve bank of australia|mexico|mexican|australia|australian|china|chinese)\b.{0,100}\b(?:rate|policy|inflation|cpi|gdp|jobs|tariff|trade|decision|stimulus)\b|(?:メキシコ|豪州|豪中銀|中国).{0,40}(?:金利|政策|物価|雇用|関税|景気|GDP)'),
 ('policy',r'\b(?:fed|federal reserve|fomc|boj|bank of japan)\b.{0,100}\b(?:rate|decision|statement|policy|hike|cut)\b|日銀.{0,40}(?:金利|利上げ|利下げ|政策|決定)|(?:FRB|FOMC).{0,40}(?:金利|利上げ|利下げ|政策)'),
 ('intervention',r'\b(?:yen|japan|currency|fx)\b.{0,80}\bintervention\b|\bintervention\b.{0,80}\b(?:yen|japan|currency|fx)\b|為替介入|円買い介入'),
 ('macro',r'\b(?:us|u\.s\.|united states|japan|japanese|american)\b.{0,100}\b(?:cpi|inflation|payrolls|jobs report|pce|gdp|unemployment)\b|\b(?:nonfarm payrolls|non-farm payrolls)\b|(?:米国|米|日本).{0,20}(?:雇用統計|消費者物価|CPI|PCE|GDP)'),
 ('shock',r'\b(?:yen|usd/jpy|usdjpy|dollar|treasury yields)\b.{0,100}\b(?:surge|plunge|crash|spike|emergency|shock)\b|(?:円|ドル|米国債).{0,20}(?:急騰|急落|急変|緊急)'),
 ('geopolitics',r'\b(?:war|military strike|missile attack|sanctions|ceasefire)\b.{0,100}\b(?:yen|dollar|japan|oil|markets)\b|(?:戦争|軍事攻撃|制裁|停戦).{0,40}(?:円|ドル|原油|市場)'),
)

def bucket(now):
    # Even hours JST.
    return int((now+32400)//PERIOD)

def next_slot(now):
    return (bucket(now)+1)*PERIOD-32400

def title_key(article):
    title=unicodedata.normalize('NFKC',article['title']).casefold()
    # Google News commonly appends publisher after a spaced hyphen.
    title=re.sub(r'\s+[-–—]\s+[^-–—]+$','',title)
    return hashlib.sha256(re.sub(r'[^\w]+','',title).encode()).hexdigest()

def classify(article):
    for name,pattern in RULES:
        if re.search(pattern,article['title'],re.I):return name
    return None

def observe(state,articles,now):
    seen={k:v for k,v in state.get('seen',{}).items() if now-v<=72*3600}
    pending={k:v for k,v in state.get('pending',{}).items() if 0<=now-v['at']<=EVENT_AGE}
    baseline=not state.get('initialized')
    for a in articles:
        k=title_key(a)
        category=classify(a)
        if k not in seen and not baseline and category and 0<=now-a['at']<=EVENT_AGE:
            pending[k]=dict(a,category=category)
        seen[k]=now
    return dict(state,initialized=bool(articles) or not baseline,seen=seen,pending=pending)

def plan(state,now):
    if datetime.fromtimestamp(now,JST).weekday()>=5:return None
    if now-state.get('last_attempt',0)<COOLDOWN:return None
    if state.get('slot')!=bucket(now):return 'periodic'
    day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
    count=state.get('event_count',0) if state.get('event_day')==day else 0
    if count<EVENT_LIMIT and any(0<=now-a['at']<=EVENT_AGE for a in state.get('pending',{}).values()):return 'event'
    return None

def attempted(state,now,reason):
    day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
    count=state.get('event_count',0) if state.get('event_day')==day else 0
    return dict(state,last_attempt=now,slot=bucket(now),event_day=day,event_count=count+(reason=='event'))

def load(store):
    return json.loads(store.get('fundamental_v4','{}'))

def save(store,state):
    store.set('fundamental_v4',json.dumps(state,ensure_ascii=False))

def review_reasons(previous,current,reason,pending,now):
    reasons=[]
    if reason=='event' or pending:reasons.append('IMPORTANT_NEWS')
    if not previous or now-previous.get('at',0)>MAX_AGE:
        reasons.append('FIRST_OR_STALE')
        return reasons
    if previous.get('signal')!=current['signal']:reasons.append('DIRECTION')
    if abs(float(previous['confidence'])-float(current['confidence']))>=.10-1e-9:
        reasons.append('CONFIDENCE')
    def flags(x):
        return {unicodedata.normalize('NFKC',str(v)).strip().casefold() for v in x if str(v).strip()}
    if flags(previous.get('risk_flags',[]))!=flags(current.get('risk_flags',[])):
        reasons.append('RISK_FLAGS')
    return reasons

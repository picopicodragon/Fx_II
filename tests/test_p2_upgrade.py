from fxii.economic_calendar import parse_ics
from fxii.news_relevance import relevant
from fxii.line_notify import enqueue
from fxii.gmail_notify import fallback

def test_calendar_timezone():
    rows=parse_ics('BEGIN:VEVENT\nDTSTART;TZID=America/New_York:20261127T083000\nSUMMARY:CPI\nEND:VEVENT')
    from datetime import datetime,timezone
    assert rows[0]['at']==datetime(2026,11,27,13,30,tzinfo=timezone.utc).timestamp()
    assert parse_ics('BEGIN:VEVENT\nDTSTART:20261127\nSUMMARY:CPI\nEND:VEVENT')==[]

def test_news_relevance():
    assert relevant({'title':'Banxico rate decision'},'MXNJPY')
    assert not relevant({'title':'RBA rate decision'},'MXNJPY')

def test_gmail_only(system,monkeypatch):
    store,_,_=system
    for k in ('LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL'):monkeypatch.delenv(k,raising=False)
    for k,v in dict(GMAIL_ENABLED='true',GMAIL_USER='a@example.com',GMAIL_TO='b@example.com',GMAIL_APP_PASSWORD='abcdefghijklmnop').items():monkeypatch.setenv(k,v)
    with store.connect() as db:assert enqueue(db,'警告・異常','test','test',now=10000)
    assert fallback(store,'LINE unavailable',10000,lambda *a:'accepted')['status']=='accepted'

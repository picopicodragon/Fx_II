import pytest
from fxii.next_policy import utc_evidence,meaningful,cooldown
from fxii.config import Settings

def test_clock_evidence():
    r=utc_evidence({'M5':{'t':7900}},7200,1000)
    assert r['M5']['t']==700 and r['M5']['broker_open_epoch']==7900
    with pytest.raises(ValueError):utc_evidence({'M5':{'t':9000}},7200,1000)
    with pytest.raises(ValueError):utc_evidence({},None,1000)

def test_technical_filter():
    e=[dict(frame='M5',indicator='macd'),dict(frame='H1',indicator='ema')]
    assert meaningful(e)==e[1:]
    assert cooldown(Settings(),e)==3600

def test_rss_host_backoff(system):
    from fxii.news import fetch_controlled
    store,_,_=system;calls=[]
    def f(urls):calls.extend(urls);return [],['HTTP 429']
    urls=['https://news.google.com/a','https://news.google.com/b']
    fetch_controlled(store,urls,1000,f)
    fetch_controlled(store,urls,1300,f)
    assert len(calls)==1

def test_gmail_budget(system,monkeypatch):
    from fxii.gmail_notify import deliver,status
    store,_,_=system
    for k,v in dict(GMAIL_ENABLED='true',GMAIL_USER='a@example.com',GMAIL_TO='b@example.com',GMAIL_APP_PASSWORD='abcdefghijklmnop').items():monkeypatch.setenv(k,v)
    import time
    now=time.time()
    assert deliver(store,'test',[],'test',lambda *a:'accepted',now)['status']=='accepted'
    assert deliver(store,'test',[],'test',lambda *a:'accepted',now+1)['status']=='blocked'
    assert status(store)['daily']==1

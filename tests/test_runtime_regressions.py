import pytest
import hashlib,time
from fxii.line_notify import enqueue,recipient_binding,config as line_config
from fxii.gmail_notify import fallback
from fxii.webapp import sse_frame

def setup_notifications(monkeypatch):
    for k,v in dict(LINE_ACCESS_TOKEN='test-token',LINE_USER_ID='U'+'a'*32,LINE_URL='https://api.line.me/v2/bot/message/push',GMAIL_ENABLED='true',GMAIL_USER='a@example.com',GMAIL_TO='b@example.com',GMAIL_APP_PASSWORD='abcdefghijklmnop').items():monkeypatch.setenv(k,v)

def test_sse_wire_format():
    assert sse_frame('refresh',{'at':1})=='event: refresh\ndata: {"at":1}\n\n'

def test_real_line_binding_to_gmail(system,monkeypatch):
    setup_notifications(monkeypatch)
    store,_,_=system;now=time.time()
    with store.connect() as db:
        assert enqueue(db,'警告・異常','regression','test',now)
        binding=db.execute('SELECT recipient FROM line_binding').fetchone()[0]
    assert binding==recipient_binding(line_config()[0])
    calls=[]
    def transport(*args):calls.append(args);return 'accepted'
    assert fallback(store,'daily cap',now,transport)['status']=='accepted'
    assert len(calls)==1
    with store.connect() as db:assert db.execute('SELECT status FROM line_outbox').fetchone()[0]=='gmail_accepted'
    fallback(store,'daily cap',now+100,transport)
    assert len(calls)==1

def test_ambiguous_line_not_forwarded(system,monkeypatch):
    setup_notifications(monkeypatch)
    store,_,_=system;now=time.time()
    with store.connect() as db:
        enqueue(db,'警告・異常','regression','test',now)
        db.execute("UPDATE line_outbox SET status='failed',attempts=2,detail='HTTP 401'")
    assert fallback(store,'daily cap',now,lambda *a:pytest.fail('unexpected send')) is None

def test_gmail_unknown_not_repeated(system,monkeypatch):
    setup_notifications(monkeypatch)
    store,_,_=system;now=time.time()
    with store.connect() as db:enqueue(db,'警告・異常','regression','test',now)
    assert fallback(store,'daily cap',now,lambda *a:'unknown')['status']=='unknown'
    with store.connect() as db:assert db.execute('SELECT status FROM line_outbox').fetchone()[0]=='gmail_unknown'

def test_retry_after(system):
    from fxii.news import fetch_controlled
    store,_,_=system;calls=[]
    def fetcher(urls):calls.extend(urls);return [],['HTTP 429 retry_after=7200']
    urls=['https://news.google.com/a']
    fetch_controlled(store,urls,1000,fetcher)
    fetch_controlled(store,urls,2000,fetcher)
    assert len(calls)==1

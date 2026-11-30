from fxii import notification_policy as policy
from fxii import line_notify as line
import time

def configured(monkeypatch):
    for k,v in dict(LINE_ACCESS_TOKEN='test-token',LINE_USER_ID='U'+'a'*32,LINE_URL=line.URL,GMAIL_ENABLED='true',GMAIL_USER='a@example.com',GMAIL_TO='b@example.com',GMAIL_APP_PASSWORD='abcdefghijklmnop').items():monkeypatch.setenv(k,v)

def test_primary_mail_and_legacy_expiration(system,monkeypatch):
    configured(monkeypatch)
    store,_,_=system
    store.event('WARN','news','old')
    policy.activate(store)
    store.event('WARN','loop','test-token')
    store.put_decision('technical:AUDUSD','BUY',.8,'test',{'mode':'observation','symbol':'AUDUSD','account':123})
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM line_outbox WHERE status='pending'").fetchone()[0]==0
        assert db.execute('SELECT COUNT(*) FROM primary_mail_outbox').fetchone()[0]==2
    calls=[]
    def fake(cfg,body,subject):
        assert 'test-token' not in body
        calls.append(body);return 'accepted'
    assert policy.tick_mail(store,transport=fake)=='accepted'
    policy.tick_mail(store,now=time.time()+2000,transport=fake)
    assert len(calls)==1

def test_verified_position_changes_both_channels(system,monkeypatch):
    configured(monkeypatch)
    store,_,s=system;policy.activate(store)
    p=dict(ticket=1,side='BUY',lots=.01,sl=149.,tp=151.,pnl=0,swap=0,magic=260112,symbol='USDJPY')
    store.record_pair(s,[],[])
    store.record_pair(s,[p],[])
    store.record_pair(s,[dict(p,pnl=10)],[])
    store.record_pair(s,[dict(p,sl=149.5)],[])
    store.record_pair(s,[],None)
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM line_outbox WHERE status='pending'").fetchone()[0]==2
    t=dict(ticket=1,side='BUY',lots=.01,open_price=150,close_price=151,pnl=10,swap=0,commission=0,net=10,open_time=100,close_time=200)
    store.record_pair(s,[],[t])
    store.record_pair(s,[],[t])
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM line_outbox WHERE status='pending'").fetchone()[0]==3
        assert db.execute('SELECT COUNT(*) FROM primary_mail_outbox').fetchone()[0]==3
    assert policy.tick_mail(store,transport=lambda *a:'unknown')=='unknown'
    assert policy.tick_mail(store,now=time.time()+2000,transport=lambda *a: (_ for _ in ()).throw(AssertionError())) is None

def test_journal_auth_filter_pagination(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system;old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        store.event('INFO','test','first')
        store.event('WARN','test','second')
        store.event('WARN','test','third')
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/journal').status_code==401
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        d=c.get('/api/journal?level=WARN&limit=1',headers=h).json()
        assert d['events'][0]['message']=='third' and d['next_before']
        d=c.get('/api/journal?level=WARN&limit=1&before='+str(d['next_before']),headers=h).json()
        assert d['events'][0]['message']=='second' and d['next_before'] is None
        assert c.get('/api/journal?limit=1001',headers=h).status_code==422
        assert c.post('/api/line/test',headers=h).status_code==409
    finally:webapp.engine=old

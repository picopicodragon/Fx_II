from datetime import datetime
from fxii import notification_policy as p,gmail_notify as g,line_notify as line
from test_notification_policy import configured

NOW=datetime(2026,12,2,9,tzinfo=line.JST).timestamp()

def log(db,n=301):
    for i in range(n):
        db.execute("INSERT INTO gmail_log(at,day,kind,status,detail) VALUES(?,?,'primary','accepted','old')",(NOW-7201+i,'2026-12-02'))

def enqueue(db,cat,key,at):
    p.enqueue_mail(db,cat,key,key,now=at,force=True)

def test_no_local_count_cap_and_independent_urgent(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    calls=[]
    def send(cfg,body,subject):
        calls.append((body,subject));return 'accepted'
    with store.connect() as db:
        g.schema(db);log(db)
        enqueue(db,'稼働・分析','normal',NOW-7200)
        enqueue(db,p.POSITION,'position',NOW)
    assert p.tick_mail(store,NOW,send)=='accepted'
    assert 'position' in calls[0][0] and 'normal' not in calls[0][0]
    assert p.tick_mail(store,NOW+1,send)=='accepted'
    with store.connect() as db:enqueue(db,'復旧','recover',NOW+2)
    assert p.tick_mail(store,NOW+2,send)=='accepted'
    assert 'recover' in calls[-1][0]
    with store.connect() as db:enqueue(db,'稼働・分析','next normal',NOW+2)
    assert p.tick_mail(store,NOW+3,send) is None
    assert p.tick_mail(store,NOW+7202,send)=='accepted'

def test_digest_summary_and_no_early_send(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    with store.connect() as db:
        for i in range(21):enqueue(db,'稼働・分析','event '+str(i),NOW)
    calls=[]
    def send(cfg,body,subject):
        calls.append(body);return 'accepted'
    assert p.tick_mail(store,NOW+7199,send) is None
    assert p.tick_mail(store,NOW+7200,send)=='accepted'
    assert '21件' in calls[0] and 'その他 11件' in calls[0]
    assert '発報日時：2026/12/02 11:00:00 JST' in calls[0]
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM primary_mail_outbox WHERE status='accepted'").fetchone()[0]==21

def test_provider_backoff_no_ambiguous_resend(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    with store.connect() as db:enqueue(db,p.POSITION,'first',NOW)
    assert p.tick_mail(store,NOW,lambda *a:'unknown')=='unknown'
    with store.connect() as db:enqueue(db,p.POSITION,'second',NOW+1)
    assert p.tick_mail(store,NOW+299,lambda *a:None) is None
    calls=[]
    def send(cfg,body,subject):
        calls.append(body);return 'accepted'
    assert p.tick_mail(store,NOW+300,send)=='accepted'
    assert 'second' in calls[0] and 'first' not in calls[0]

def test_manual_test_no_daily_cap_but_interval(system,monkeypatch):
    configured(monkeypatch);store,_,_=system
    with store.connect() as db:g.schema(db);log(db)
    send=lambda *a:'accepted'
    for i in range(3):assert g.deliver(store,'test',[],'test',send,NOW+i*31)['status']=='accepted'
    assert g.deliver(store,'test',[],'test',send,NOW+63)['status']=='blocked'

def test_order_alert_is_gmail_only(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    store.event('WARN','demo_order_alert','USDJPY order #7: rejected')
    with store.connect() as db:
        assert db.execute('SELECT category FROM primary_mail_outbox').fetchone()[0]=='発注異常'
        assert db.execute('SELECT COUNT(*) FROM line_outbox').fetchone()[0]==0

def test_sender_pin_blocks_wrong_bot(monkeypatch):
    import hashlib
    expected='U'+'a'*32
    monkeypatch.setenv('FXII_LINE_EXPECTED_BOT_ID',expected)
    provider=dict(account=hashlib.sha256(('U'+'b'*32).encode()).hexdigest(),at=NOW,kind='limited',remaining=100)
    assert line.provider_block(provider,NOW)
    provider['account']=hashlib.sha256(expected.encode()).hexdigest()
    assert line.provider_block(provider,NOW) is None

def test_explicit_important_news_bypasses_digest(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    with store.connect() as db:
        enqueue(db,'稼働・分析','ordinary',NOW)
        enqueue(db,'重要ニュース','important',NOW)
    calls=[]
    assert p.tick_mail(store,NOW,lambda cfg,body,subject:(calls.append(body) or 'accepted'))=='accepted'
    assert 'important' in calls[0] and 'ordinary' not in calls[0]

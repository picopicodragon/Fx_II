import time
from fxii.line_notify import config,tick,status,URL,enqueue

def fake_provider(cfg):
    return dict(account='fake-account',kind='limited',limit=200,used=0)

def setup_env(monkeypatch):
    monkeypatch.setenv('LINE_ACCESS_TOKEN','test-token')
    monkeypatch.setenv('LINE_USER_ID','U'+'a'*32)
    monkeypatch.setenv('LINE_URL',URL)

def test_config_rejects_redirect_target(monkeypatch):
    setup_env(monkeypatch)
    assert config()[0]
    monkeypatch.setenv('LINE_URL','https://example.com')
    assert config()[0] is None

def test_warning_dedup_and_retry(system,monkeypatch):
    setup_env(monkeypatch)
    store,_,_=system
    store.event('WARN','news','test-token')
    store.event('WARN','news','different text')
    store.event('INFO','multi_fundamental','3-pair periodic complete')
    assert status(store)['counts']=={'pending':1}
    keys=[]
    def send(c,body,key):
        assert 'test-token' not in body
        keys.append(key)
        return 'retry' if len(keys)==1 else 'accepted'
    now=time.time()
    tick(store,send,now,reader=fake_provider)
    tick(store,send,now+61,reader=fake_provider)
    assert keys[0]==keys[1]
    assert status(store)['counts']=={'accepted':1}

def test_signal_changes_only(system,monkeypatch):
    setup_env(monkeypatch)
    store,_,_=system
    for signal in ('HOLD','SELL','SELL','HOLD'):
        store.put_decision('technical:MXNJPY',signal,.75,'reason',{'mode':'observation','symbol':'MXNJPY'})
    assert status(store)['counts']=={'pending':2}

def test_daily_limit(system,monkeypatch):
    setup_env(monkeypatch)
    store,_,_=system
    now=time.time()
    with store.connect() as db:
        for i in range(6):enqueue(db,'test',str(i),'test',now=now)
    for i in range(6):tick(store,lambda *a:'accepted',now,reader=fake_provider)
    assert status(store)['counts']=={'accepted':5,'pending':1}

def test_disabled_no_queue(system,monkeypatch):
    monkeypatch.delenv('LINE_ACCESS_TOKEN',raising=False)
    monkeypatch.setenv('GMAIL_ENABLED','false')
    store,_,_=system
    store.event('ERROR','loop','test')
    assert status(store)['counts']=={}


def test_manual_diagnostic_bypasses_hour_dedup(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    now=time.time()
    with store.connect() as db:enqueue(db,'テスト','manual-test','old',now=now-60)
    keys=[]
    def send(c,body,key):
        keys.append(key)
        return 'accepted'
    r=test_send(store,send,now,reader=fake_provider)
    assert r['status']=='accepted' and len(keys)==1
    assert test_send(store,send,now+1,reader=fake_provider)['status']=='blocked'
    assert test_send(store,send,now+31,reader=fake_provider)['status']=='accepted'
    assert keys[0]!=keys[1]

def test_manual_diagnostic_reports_cap(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    now=time.time()
    with store.connect() as db:
        for i in range(5):enqueue(db,'test',str(i),'test',now=now)
    for i in range(5):tick(store,lambda *a:'accepted',now,reader=fake_provider)
    assert test_send(store,lambda *a:'accepted',now,reader=fake_provider)['status']=='accepted'
    assert status(store)['test_used']==1
    assert status(store)['daily_used']==5

def test_manual_diagnostic_reports_http_error(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    r=test_send(store,lambda *a:'HTTP 429 monthly limit',reader=fake_provider)
    assert r['status']=='failed' and '429' in r['detail']


def test_provider_exhaustion(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    r=test_send(store,lambda *a: (_ for _ in ()).throw(AssertionError()),reader=lambda c:dict(account='bot',kind='limited',limit=200,used=200))
    assert r['status']=='blocked'
    assert status(store)['provider']['remaining']==0

def test_rejected_first_attempt_releases_quota(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    assert test_send(store,lambda *a:'HTTP 429 monthly limit',reader=fake_provider)['status']=='failed'
    assert status(store)['monthly_used']==0
    assert test_send(store,lambda *a:'accepted',reader=fake_provider)['status']=='blocked'

def test_provider_failure_fails_closed(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    def bad(c):raise OSError('secret')
    r=test_send(store,lambda *a:'accepted',reader=bad)
    assert r['status']=='blocked' and 'secret' not in r['detail']

def test_credential_change_rechecks_provider_and_discards_old_pending(system,monkeypatch):
    setup_env(monkeypatch)
    store,_,_=system
    store.event('WARN','news','old')
    monkeypatch.setenv('LINE_ACCESS_TOKEN','new-token')
    tick(store,lambda *a: (_ for _ in ()).throw(AssertionError()),reader=fake_provider)
    assert status(store)['counts']=={'expired':1}

def test_warning_reserve():
    from fxii.line_notify import local_block
    assert local_block(0,120,0,120,'normal')
    assert local_block(0,120,0,120,'test')
    assert not local_block(0,120,0,120,'warning')
    assert local_block(0,150,0,120,'warning')

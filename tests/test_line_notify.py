import time
from fxii.line_notify import config,tick,status,URL,enqueue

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
    tick(store,send,now)
    tick(store,send,now+61)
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
    for i in range(6):tick(store,lambda *a:'accepted',now)
    assert status(store)['counts']=={'accepted':5,'pending':1}

def test_disabled_no_queue(system,monkeypatch):
    monkeypatch.delenv('LINE_ACCESS_TOKEN',raising=False)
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
    r=test_send(store,send,now)
    assert r['status']=='accepted' and len(keys)==1
    assert test_send(store,send,now+1)['status']=='blocked'
    assert test_send(store,send,now+31)['status']=='accepted'
    assert keys[0]!=keys[1]

def test_manual_diagnostic_reports_cap(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    now=time.time()
    with store.connect() as db:
        for i in range(5):enqueue(db,'test',str(i),'test',now=now)
    for i in range(5):tick(store,lambda *a:'accepted',now)
    assert test_send(store,lambda *a: (_ for _ in ()).throw(AssertionError()),now)['status']=='blocked'
    assert status(store)['daily_used']==5

def test_manual_diagnostic_reports_http_error(system,monkeypatch):
    from fxii.line_notify import test_send
    setup_env(monkeypatch)
    store,_,_=system
    r=test_send(store,lambda *a:'HTTP 429 monthly limit')
    assert r['status']=='failed' and '429' in r['detail']

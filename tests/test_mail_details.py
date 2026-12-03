import json,time
from fxii import notification_policy as p,mail_details as d
from test_notification_policy import configured

def test_warning_japanese_and_secret_not_forwarded(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    monkeypatch.setenv('OPENAI_API_KEY','SECRET-UNIQUE')
    store.event('WARN','multi_technical','AUDUSD: PermissionError: C:\\secret\\executor.csv SECRET-UNIQUE https://private.example/?key=unknown-secret')
    calls=[]
    assert p.tick_mail(store,transport=lambda cfg,body,subject:(calls.append((body,subject)) or 'accepted'))=='accepted'
    body,subject=calls[0]
    assert subject=='【Fx_II】重要・取引通知'
    for term in ('AUDUSD','テクニカル分析','PermissionError','状況：','原因：','影響：','確認：'):assert term in body
    for secret in ('SECRET-UNIQUE','private.example','unknown-secret','executor.csv'):assert secret not in body

def test_news_and_ai_details():
    body=d.warning('WARN','news','www.boj.or.jp: HTTP 429 retry_after=300; news.google.com: URLError; evil.example: HTTP 403')
    assert '日本銀行' in body and 'HTTP 429' in body and '300秒' in body and 'Googleニュース' in body
    assert 'evil.example' not in body
    body=d.warning('WARN','ai_context','Fundamental context normalized: AUDUSD BUY/SELL/sufficient -> HOLD/UNKNOWN/conflicting')
    assert 'AUDUSD' in body and '買い / 売り / 情報十分 → 見送り / 方向不明 / 根拠不一致' in body
    assert '180秒' in d.warning('WARN','feed_health','AUDUSD: quote or observer unavailable')
    assert '復帰' in d.recovery('AUDUSD: observation restored')

def test_order_rejected_vs_unknown_and_no_raw_payload(system,monkeypatch):
    configured(monkeypatch);store,b,s=system;p.activate(store);now=time.time()
    with store.connect() as db:
        for i,status in ((7,'rejected'),(8,'unknown')):
            db.execute('INSERT INTO demo_transport(id,account,server,symbol,action,created,expires,status,payload,detail) VALUES(?,?,?,?,?,?,?,?,?,?)',(i,s['account'],s['server'],'AUDUSD','OPEN',now,now+15,status,json.dumps(dict(side='SELL',lots=.02,sl=.66517,tp=.66078,secret='hidden-raw-payload')),'hidden-raw-detail'))
    store.event('WARN','demo_order_alert','AUDUSD order #7: rejected (UNCERTAIN_138)')
    store.event('WARN','demo_order_alert','AUDUSD order #8: unknown')
    calls=[]
    assert p.tick_mail(store,transport=lambda cfg,body,subject:(calls.append(body) or 'accepted'))=='accepted'
    body=calls[0]
    for term in ('#7','#8','リクオート','UNCERTAIN_138','要求数量：0.02 Lot','要求SL：0.66517','約定の有無を確認できず','自動再送なし'):assert term in body
    assert 'hidden-raw' not in body

def test_position_mail_detail_without_line_policy_change(system,monkeypatch):
    configured(monkeypatch);store,b,s=system;p.activate(store)
    pos=dict(ticket=7,side='BUY',lots=.01,sl=149.,tp=151.,price=150.,pnl=0,swap=0,magic=260112,symbol='USDJPY')
    store.record_pair(s,[],[]);store.record_pair(s,[pos],[])
    store.record_pair(s,[],None)
    t=dict(ticket=7,side='BUY',lots=.01,open_price=150,close_price=151,pnl=100,swap=-5,commission=-2,net=93,open_time=100,close_time=200)
    store.record_pair(s,[],[t]);store.record_pair(s,[],[t])
    with store.connect() as db:
        mails=[r[0] for r in db.execute('SELECT body FROM primary_mail_outbox ORDER BY id')]
        lines=[r[0] for r in db.execute('SELECT body FROM line_outbox ORDER BY id')]
    assert len(mails)==len(lines)==2
    assert '建値：150.000' in mails[0] and 'SL 149.000' in mails[0]
    assert '純損益：93.00 円' in mails[1] and '注文Swap -5.00' in mails[1]
    assert '決済理由・残高調整の帰属は未照合' in mails[1]
    assert '純損益' not in lines[1]

def test_unknown_exception_and_ordinary_dedup(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    store.event('ERROR','loop','unknown private secret xyz')
    store.event('ERROR','loop','unknown private secret abc')
    with store.connect() as db:
        rows=[r[0] for r in db.execute('SELECT body FROM primary_mail_outbox')]
    assert len(rows)==1 and '詳細原因は未特定' in rows[0]
    assert 'private secret' not in rows[0]


def test_halt_uses_only_known_stored_block_reason(system,monkeypatch):
    configured(monkeypatch);store,_,_=system;p.activate(store)
    store.set('demo_block_v2','First execution acknowledged; review before further entries')
    store.event('WARN','demo_execution_halt','Demo entry permission revoked: ValueError')
    with store.connect() as db:body=db.execute('SELECT body FROM primary_mail_outbox').fetchone()[0]
    assert '前回発注の確認が必要' in body
    body=d.warning('WARN','demo_execution_halt','Demo entry permission revoked: ValueError','secret raw exception text')
    assert 'secret raw' not in body and '検証に失敗' in body

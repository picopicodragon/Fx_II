"""Bounded Gmail fallback, no credential logging or automatic ambiguous resend."""
import os,re,ssl,smtplib,time,threading,hashlib
from email.message import EmailMessage
from datetime import datetime
from zoneinfo import ZoneInfo
JST=ZoneInfo('Asia/Tokyo')
LOCK=threading.Lock()
DIGEST_SECONDS=7200

def backoff(db,now):
    row=db.execute('SELECT at,status FROM gmail_log ORDER BY id DESC LIMIT 1').fetchone()
    if not row or row[1]=='accepted':return 0
    status=row[1]
    delay=900 if status.startswith('SMTP 4') else 3600 if status.startswith('SMTP 5') or status=='failed' else 300
    return max(0,int(row[0]+delay-now+0.999))


def config():
    if os.getenv('GMAIL_ENABLED','').lower()!='true':return None
    u=os.getenv('GMAIL_USER','').strip();p=os.getenv('GMAIL_APP_PASSWORD','').replace(' ','');to=os.getenv('GMAIL_TO','').strip()
    if not all(re.fullmatch(r'[^\s@<>;,]+@[^\s@<>;,]+\.[^\s@<>;,]+',x) for x in (u,to)) or len(p)!=16 or any(c.isspace() for c in p):return None
    if os.getenv('GMAIL_SMTP_HOST','smtp.gmail.com')!='smtp.gmail.com' or os.getenv('GMAIL_SMTP_PORT','465')!='465':return None
    return u,p,to

def gmail_binding(cfg):return 'gmail:'+hashlib.sha256((cfg[0]+'|'+cfg[2]).encode()).hexdigest()

def schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS gmail_log (id INTEGER PRIMARY KEY,at REAL NOT NULL,day TEXT NOT NULL,kind TEXT NOT NULL,status TEXT NOT NULL,detail TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS gmail_items (outbox_id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL)")

def counts(db,day):
    return tuple(db.execute("SELECT COALESCE(SUM(day=?),0),COUNT(*),COALESCE(SUM(day=? AND kind='test'),0) FROM gmail_log WHERE substr(day,1,7)=?",(day,day,day[:7])).fetchone())

def send(cfg,body,subject):
    msg=EmailMessage();msg['From']=cfg[0];msg['To']=cfg[2];msg['Subject']=subject;msg.set_content(body)
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com',465,timeout=10,context=ssl.create_default_context()) as s:
            s.login(cfg[0],cfg[1])
            refused=s.send_message(msg)
            return 'failed' if refused else 'accepted'
    except smtplib.SMTPResponseException as ex:return 'SMTP '+str(ex.smtp_code)
    except smtplib.SMTPRecipientsRefused:return 'failed'
    except Exception:return 'unknown'

def status(store):
    day=datetime.now(JST).strftime('%Y-%m-%d')
    with store.connect() as db:
        schema(db);d,m,t=counts(db,day);r=db.execute('SELECT status,detail,at FROM gmail_log ORDER BY id DESC LIMIT 1').fetchone()
        waiting=backoff(db,time.time())
        queue={}; queue_audit=[]
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='primary_mail_outbox'").fetchone():
            queue={row[0]:row[1] for row in db.execute('SELECT status,COUNT(*) FROM primary_mail_outbox GROUP BY status')}
            queue_audit=[dict(status=x[0],category=x[1],count=x[2],oldest_age_seconds=max(0,time.time()-x[3])) for x in db.execute("SELECT status,category,COUNT(*),MIN(created) FROM primary_mail_outbox WHERE status IN ('pending','unknown','failed') GROUP BY status,category")]
    return dict(queue_audit=queue_audit,configured=config() is not None,daily=d,monthly=m,last=(r[0]+' '+r[1]) if r else None,last_at=r[2] if r else None,local_count_limit=None,digest_minutes=DIGEST_SECONDS//60,backoff_seconds=waiting,queue=queue)

def deliver(store,kind,rows,reason,transport=send,now=None):
    cfg=config()
    if cfg is None:return dict(status='blocked',detail='Gmail環境変数未設定')
    now=time.time() if now is None else now;day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
    with LOCK:
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE');schema(db)
            if backoff(db,now):return dict(status='blocked',detail='Gmail送信障害後の待機中')
            if kind=='test' and db.execute("SELECT 1 FROM gmail_log WHERE kind='test' AND at>?",(now-30,)).fetchone():return dict(status='blocked',detail='30秒間隔')
            if kind!='test':
                rows=[r for r in rows if not db.execute('SELECT 1 FROM gmail_items WHERE outbox_id=?',(r['id'],)).fetchone()]
                if not rows:return dict(status='blocked',detail='対象なし')
            ident=db.execute("INSERT INTO gmail_log(at,day,kind,status,detail) VALUES(?,?,?,'sending','結果未確定')",(now,day,kind)).lastrowid
            for r in rows:db.execute('INSERT INTO gmail_items VALUES(?,?)',(r['id'],ident))
        body='Fx_II デモ監視のみ / '+reason+'\n\n'+('\n\n'.join(r['body'] for r in rows) if rows else 'Gmail接続テスト')
        # Existing LINE sanitizer plus Gmail values; never raw exception.
        for v in cfg:
            if v:body=body.replace(v,'[非表示]')
        try:result=transport(cfg,body[:12000],'【Fx_II】'+('Gmailテスト' if kind=='test' else 'LINE代替通知'))
        except Exception:result='unknown'
        with store.connect() as db:
            db.execute('UPDATE gmail_log SET status=?,detail=? WHERE id=?',(result,reason,ident))
            if result in ('accepted','unknown'):
                for r in rows:db.execute("UPDATE line_outbox SET status=?,detail=? WHERE id=? AND status IN ('pending','failed')",('gmail_accepted' if result=='accepted' else 'gmail_unknown','Gmail SMTP受理' if result=='accepted' else 'Gmail結果不明・自動再送停止',r['id']))
        return dict(status=result,detail='SMTP受理。端末受信を確認' if result=='accepted' else 'Gmail送信結果 '+result)

def fallback(store,reason,now=None,transport=send):
    if config() is None:return
    now=time.time() if now is None else now
    from .line_notify import config as lc,recipient_binding
    c,_=lc()
    # Never forward legacy or recipient-changed pending data.
    binding=recipient_binding(c) if c else gmail_binding(config())
    with store.connect() as db:
        schema(db)
        db.execute('CREATE TABLE IF NOT EXISTS line_binding (outbox_id INTEGER PRIMARY KEY,recipient TEXT NOT NULL)')
        rows=[dict(r) for r in db.execute("""SELECT o.* FROM line_outbox o JOIN line_binding b ON b.outbox_id=o.id
            WHERE b.recipient=? AND o.created>=? AND o.fingerprint<>? AND o.status IN ('pending','failed')
            AND (o.attempts=0 OR (o.status='failed' AND o.attempts=1 AND (o.detail IN ('HTTP 400','HTTP 401','HTTP 403','HTTP 404','HTTP 413','HTTP 415','HTTP 422','HTTP 429') OR o.detail LIKE 'HTTP 429 %')))
            AND NOT EXISTS(SELECT 1 FROM gmail_items g WHERE g.outbox_id=o.id)
            ORDER BY CASE WHEN o.body LIKE '【Fx_II 警告・異常】%' THEN 0 ELSE 1 END,o.id LIMIT 10""",(binding,now-3600,hashlib.sha256(b'manual-test').hexdigest()))]
        if not rows:return
        warning=rows[0]['body'].startswith('【Fx_II 警告・異常】')
        last=db.execute("SELECT MAX(at) FROM gmail_log WHERE kind!='test'").fetchone()[0] or 0
        if not warning and now-last<DIGEST_SECONDS:return
        if warning:rows=[r for r in rows if r['body'].startswith('【Fx_II 警告・異常】')]
    return deliver(store,'fallback',rows,reason,transport,now)

"""Local LINE push worker. Never execute orders, never expose credentials."""
import hashlib,json,os,re,threading,time,uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError

URL='https://api.line.me/v2/bot/message/push'
JST=ZoneInfo('Asia/Tokyo')
DAILY_LIMIT=5
MONTHLY_LIMIT=150
TTL=6*3600
COOLDOWN=3600
TEST_COOLDOWN=30
SEND_LOCK=threading.Lock()

def config():
    token=os.environ.get('LINE_ACCESS_TOKEN','').strip()
    user=os.environ.get('LINE_USER_ID','').strip()
    url=os.environ.get('LINE_URL','').strip()
    if not token or not user or not url:return None,'環境変数不足'
    if url!=URL:return None,'LINE_URL は公式 push URL のみ許可'
    if not re.fullmatch(r'U[0-9a-fA-F]{32}',user):return None,'LINE_USER_ID の形式不正'
    if any(c.isspace() for c in token):return None,'LINE_ACCESS_TOKEN の形式不正'
    return (token,user,url),None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def push(cfg,text,retry_key):
    token,user,url=cfg
    req=Request(url,data=json.dumps({'to':user,'messages':[{'type':'text','text':text[:1800]}]},ensure_ascii=False).encode('utf-8'),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json','X-Line-Retry-Key':retry_key},method='POST')
    try:
        with build_opener(NoRedirect()).open(req,timeout=8) as res:
            return 'accepted' if 200<=res.status<300 else 'HTTP '+str(res.status)
    except HTTPError as ex:
        if ex.code==409 and ex.headers.get('x-line-accepted-request-id'):return 'accepted'
        if ex.code==429:
            try:
                body=json.loads(ex.read(4096))
                if 'monthly limit' in str(body.get('message','')).lower():return 'HTTP 429 monthly limit'
            except (ValueError,OSError):pass
            return 'HTTP 429 rate limit'
        return 'retry' if ex.code>=500 else 'HTTP '+str(ex.code)
    except (OSError,ValueError):return 'retry'

def safe_text(text):
    text=str(text)
    for key in ('LINE_ACCESS_TOKEN','LINE_USER_ID','OPENAI_API_KEY'):
        value=os.environ.get(key,'')
        if value:text=text.replace(value,'[非表示]')
    text=re.sub(r'(?i)Bearer\s+\S+','Bearer [非表示]',text)
    text=re.sub(r'\bU[0-9a-fA-F]{32}\b','[非表示]',text)
    return text[:800]

def event_notice(level,kind,message):
    # Keep ordinary periodic analysis and raw indicator transitions local.
    if kind=='line':return None
    if level in ('WARN','WARNING','ERROR','CRITICAL'):
        # Never forward raw exceptions / URLs / credential-bearing messages.
        sym=next((s for s in ('USDJPY','MXNJPY','AUDJPY') if str(message).startswith(s+':')), '')
        return ('警告・異常',kind+':'+sym,'対象: '+safe_text(kind)+' '+sym+'\n詳細はFx_IIのイベントログを確認してください。')
    if kind=='system':return ('お知らせ','system','Fx_II 起動（デモ監視モード）')
    if kind=='multi_fundamental' and '3-pair event complete' in message:return ('重要ニュース','news-event','重要ニュースによる3通貨一括分析完了')
    if kind in ('command','history'):return ('操作・取引',kind,safe_text(message))
    return None

def enqueue(db,category,key,text,now=None,force=False):
    now=time.time() if now is None else now
    fp=hashlib.sha256(key.encode()).hexdigest()
    if not force:
        if db.execute('SELECT 1 FROM line_outbox WHERE fingerprint=? AND created>?',(fp,now-COOLDOWN)).fetchone():return False
    db.execute('INSERT INTO line_outbox(created,fingerprint,body,retry_key,status,next_at,attempts) VALUES(?,?,?,?,?,?,0)',(now,fp,'【Fx_II '+category+'】\n'+datetime.fromtimestamp(now,JST).strftime('%Y/%m/%d %H:%M JST')+'\n'+safe_text(text),str(uuid.uuid4()),'pending',now))
    return True

def event_hook(db,level,kind,message):
    if config()[0] is None:return
    n=event_notice(level,kind,message)
    if n:enqueue(db,*n)

def decision_hook(db,kind,signal,confidence,metadata):
    if config()[0] is None or metadata.get('mode')!='observation':return
    symbol=metadata.get('symbol')
    if symbol not in ('USDJPY','MXNJPY','AUDJPY'):return
    if not kind.startswith('technical'):return
    key='line_signal:'+symbol
    old=db.execute('SELECT value FROM kv WHERE key=?',(key,)).fetchone()
    prev=old[0] if old else None
    db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,signal))
    if prev!=signal and (signal in ('BUY','SELL','CLOSE') or prev in ('BUY','SELL','CLOSE')):
        enqueue(db,'AI判断変化','signal:'+symbol+':'+signal,symbol+' '+(prev or '未分析')+' → '+signal+' ('+str(round(confidence*100))+'%)\n監視のみ。注文は発行していません。')

def quota_counts(db,day):
    return tuple(db.execute("SELECT COALESCE(SUM(day=?),0),COUNT(*) FROM line_quota WHERE substr(day,1,7)=?",(day,day[:7])).fetchone())

def test_send(store,send=None,now=None):
    """Immediate authenticated diagnostic; independent of ordinary event dedup/FIFO."""
    cfg,error=config()
    if cfg is None:return dict(status='blocked',detail=error)
    if not SEND_LOCK.acquire(timeout=10):return dict(status='blocked',detail='送信処理中。少し時間を空けてください')
    try:
        now=time.time() if now is None else now
        day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            # Do not bypass local caps, nor re-use old uncertain retry keys.
            d,m=quota_counts(db,day)
            if d>=DAILY_LIMIT:return dict(status='blocked',detail='Fx_II 1日送信枠到達',daily_used=d,monthly_used=m)
            if m>=MONTHLY_LIMIT:return dict(status='blocked',detail='Fx_II 月間送信枠到達',daily_used=d,monthly_used=m)
            fp=hashlib.sha256(b'manual-test').hexdigest()
            if db.execute('SELECT 1 FROM line_outbox WHERE fingerprint=? AND created>?',(fp,now-TEST_COOLDOWN)).fetchone():
                return dict(status='blocked',detail='テスト通知は30秒間隔で実行してください')
            enqueue(db,'テスト','manual-test','LINE通知の接続テストです。注文は発行していません。',now=now,force=True)
            row=db.execute('SELECT * FROM line_outbox WHERE id=last_insert_rowid()').fetchone()
            db.execute('INSERT INTO line_quota VALUES(?,?)',(row['id'],day))
            db.execute("UPDATE line_outbox SET status='sending',attempts=1,detail='直接テスト送信中' WHERE id=?",(row['id'],))
        try:result=(send or push)(cfg,row['body'],row['retry_key'])
        except Exception:result='retry'
        # Do not silently retry a manual test after a reported failure.
        state='accepted' if result=='accepted' else 'failed'
        detail='LINE API受理成功。端末の受信を確認してください' if state=='accepted' else ('通信結果不明。時間を空けて再確認してください' if result=='retry' else result)
        with store.connect() as db:
            db.execute('UPDATE line_outbox SET status=?,detail=? WHERE id=?',(state,detail,row['id']))
        return dict(status=state,detail=detail,daily_used=d+1,monthly_used=m+1)
    finally:SEND_LOCK.release()

def status(store):
    cfg,error=config()
    with store.connect() as db:
        row=db.execute("SELECT status,created,detail FROM line_outbox ORDER BY id DESC LIMIT 1").fetchone()
        counts={r[0]:r[1] for r in db.execute("SELECT status,COUNT(*) FROM line_outbox GROUP BY status")}
        d,m=quota_counts(db,datetime.now(JST).strftime('%Y-%m-%d'))
    return dict(configured=cfg is not None,error=error,last=dict(row) if row else None,counts=counts,daily_used=d,monthly_used=m,daily_limit=DAILY_LIMIT,monthly_limit=MONTHLY_LIMIT)

def tick(store,send=push,now=None):
    if not SEND_LOCK.acquire(blocking=False):return
    try:return _tick(store,send,now)
    finally:SEND_LOCK.release()

def _tick(store,send=push,now=None):
    cfg,error=config()
    if cfg is None:return
    now=time.time() if now is None else now
    day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d');month=day[:7]
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE line_outbox SET status='expired',detail='期限切れ' WHERE status='pending' AND created<?",(now-TTL,))
        # Count reserved send slots, including unknown delivery, conservatively.
        d,m=db.execute("SELECT COALESCE(SUM(day=?),0),COUNT(*) FROM line_quota WHERE substr(day,1,7)=?",(day,month)).fetchone()
        row=db.execute("SELECT * FROM line_outbox WHERE status='pending' AND next_at<=? ORDER BY CASE WHEN attempts>0 THEN 0 ELSE 1 END,id LIMIT 1",(now,)).fetchone()
        if not row:return
        already=db.execute('SELECT 1 FROM line_quota WHERE outbox_id=? AND day=?',(row['id'],day)).fetchone()
        if not already and (d>=DAILY_LIMIT or m>=MONTHLY_LIMIT):return
        if not already:db.execute('INSERT INTO line_quota VALUES(?,?)',(row['id'],day))
        db.execute("UPDATE line_outbox SET attempts=attempts+1,next_at=? WHERE id=?",(now+60,row['id']))
    result=send(cfg,row['body'],row['retry_key'])
    attempts=row['attempts']+1
    state='accepted' if result=='accepted' else 'pending' if result=='retry' and attempts<3 else 'failed'
    with store.connect() as db:
        db.execute('UPDATE line_outbox SET status=?,detail=?,next_at=? WHERE id=?',(state,result,now+60*attempts,row['id']))

class Worker:
    def __init__(self,store):self.store=store;self.stop_event=threading.Event();self.thread=None
    def start(self):
        if self.thread and self.thread.is_alive():return
        self.stop_event.clear()
        self.thread=threading.Thread(target=self.loop,name='fxii-line',daemon=True)
        self.thread.start()
    def stop(self):
        self.stop_event.set()
        if self.thread:self.thread.join(timeout=10)
    def loop(self):
        while not self.stop_event.is_set():
            try:tick(self.store)
            except Exception:
                # Never log raw transport exceptions or re-enqueue a LINE failure.
                try:self.store.event('WARN','line','LINE worker error; inspect notification status')
                except Exception:pass
            self.stop_event.wait(15)

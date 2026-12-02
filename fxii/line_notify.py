"""Local LINE push worker. Never execute orders, never expose credentials."""
import hashlib,json,os,re,threading,time,uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError

URL='https://api.line.me/v2/bot/message/push'
JST=ZoneInfo('Asia/Tokyo')
DAILY_LIMIT=5
TEST_LIMIT=2
WARNING_RESERVE=30
QUOTA_POLL=3600
QUOTA_RETRY=300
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

def recipient_binding(cfg):
    # Keep existing binding format compatible with the deployed database.
    return hashlib.sha256((cfg[0]+'\\0'+cfg[1]).encode()).hexdigest()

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
    for key in ('LINE_ACCESS_TOKEN','LINE_USER_ID','OPENAI_API_KEY','GMAIL_APP_PASSWORD','GMAIL_USER','GMAIL_TO'):
        value=os.environ.get(key,'')
        if value:text=text.replace(value,'[非表示]')
    text=re.sub(r'(?i)Bearer\s+\S+','Bearer [非表示]',text)
    text=re.sub(r'\bU[0-9a-fA-F]{32}\b','[非表示]',text)
    return text[:800]

def event_notice(level,kind,message):
    # Keep ordinary periodic analysis and raw indicator transitions local.
    if kind in ('line','gmail','notification'):return None
    if level in ('WARN','WARNING','ERROR','CRITICAL'):
        # Never forward raw exceptions / URLs / credential-bearing messages.
        sym=next((s for s in ('USDJPY','MXNJPY','AUDJPY') if str(message).startswith(s+':')), '')
        return ('警告・異常',kind+':'+sym,'対象: '+safe_text(kind)+' '+sym+'\n詳細はFx_IIのイベントログを確認してください。')
    if kind=='feed_recovered':return ('復旧','feed-recovered:'+safe_text(message).split(':')[0],safe_text(message))
    if kind=='system':return ('お知らせ','system','Fx_II 起動（デモ監視モード）')
    if kind=='multi_fundamental' and '3-pair event complete' in message:return ('重要ニュース','news-event','重要ニュースによる3通貨一括分析完了')
    if kind in ('command','history'):return ('操作・取引',kind,safe_text(message))
    return None

def enqueue(db,category,key,text,now=None,force=False):
    now=time.time() if now is None else now
    fp=hashlib.sha256(key.encode()).hexdigest()
    cfg,_=config()
    if cfg is None:
        from .gmail_notify import config as gc,gmail_binding
        mail=gc()
        if mail is None:return False
        binding=gmail_binding(mail)
    else:binding=recipient_binding(cfg)
    db.execute('CREATE TABLE IF NOT EXISTS line_binding (outbox_id INTEGER PRIMARY KEY,recipient TEXT NOT NULL)')
    if not force:
        if db.execute('SELECT 1 FROM line_outbox WHERE fingerprint=? AND created>?',(fp,now-COOLDOWN)).fetchone():return False
    db.execute('INSERT INTO line_outbox(created,fingerprint,body,retry_key,status,next_at,attempts) VALUES(?,?,?,?,?,?,0)',(now,fp,'【Fx_II '+category+'】\n'+datetime.fromtimestamp(now,JST).strftime('%Y/%m/%d %H:%M JST')+'\n'+safe_text(text),str(uuid.uuid4()),'pending',now))
    db.execute('INSERT INTO line_binding VALUES(last_insert_rowid(),?)',(binding,))
    return True

def event_hook(db,level,kind,message):
    n=event_notice(level,kind,message)
    if n:enqueue(db,*n)

def decision_hook(db,kind,signal,confidence,metadata):
    if metadata.get('mode')!='observation':return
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
    # Global local budget, even if token/account changes. Definite first-attempt
    # rejections are released; ambiguous attempts are retained.
    db.execute("DELETE FROM line_quota WHERE outbox_id IN (SELECT id FROM line_outbox WHERE status='failed' AND attempts=1 AND (detail IN ('HTTP 400','HTTP 401','HTTP 403','HTTP 404','HTTP 413','HTTP 415','HTTP 422','HTTP 429') OR detail LIKE 'HTTP 429 %'))")
    fp=hashlib.sha256(b'manual-test').hexdigest()
    d,m,t,n=db.execute("""SELECT COALESCE(SUM(q.day=? AND o.fingerprint<>?),0),COUNT(*),
        COALESCE(SUM(q.day=? AND o.fingerprint=?),0),
        COALESCE(SUM(o.body NOT LIKE '【Fx_II 警告・異常】%'),0)
        FROM line_quota q JOIN line_outbox o ON o.id=q.outbox_id
        WHERE substr(q.day,1,7)=?""",(day,fp,day,fp,day[:7])).fetchone()
    return d,m,t,n

def read_provider(cfg):
    # No redirected credentials; no raw response/exception persisted.
    def get(path):
        req=Request('https://api.line.me/v2/bot/'+path,headers={'Authorization':'Bearer '+cfg[0]},method='GET')
        with build_opener(NoRedirect()).open(req,timeout=8) as r:
            return json.loads(r.read(16384))
    info=get('info')
    quota=get('message/quota')
    use=get('message/quota/consumption')
    bot=info.get('userId')
    used=use.get('totalUsage')
    kind=quota.get('type')
    cap=quota.get('value') if kind=='limited' else None
    if not isinstance(bot,str) or not re.fullmatch(r'U[0-9a-fA-F]{32}',bot):raise ValueError('Invalid bot identity')
    if type(used) is not int or used<0 or kind not in ('limited','none') or (kind=='limited' and (type(cap) is not int or cap<0)):raise ValueError('Invalid quota')
    return dict(account=hashlib.sha256(bot.encode()).hexdigest(),limit=cap,used=used,remaining=max(0,cap-used) if cap is not None else None,kind=kind)

def token_fingerprint(cfg):return hashlib.sha256(cfg[0].encode()).hexdigest()

def provider_state(store):
    try:return json.loads(store.get('line_provider_v2','{}'))
    except (ValueError,TypeError):return {}

def save_provider(store,p):store.set('line_provider_v2',json.dumps(p))

def sync_provider(store,cfg,now,reader=read_provider,force=False):
    p=provider_state(store);month=datetime.fromtimestamp(now,JST).strftime('%Y-%m')
    same=p.get('credential')==token_fingerprint(cfg) and p.get('month')==month
    if same and not force and now<p.get('next_at',0):return p
    try:
        q=reader(cfg)
        if not isinstance(q,dict) or not q.get('account') or type(q.get('used')) is not int or q['used']<0 or q.get('kind') not in ('limited','none') or (q['kind']=='limited' and (type(q.get('limit')) is not int or q['limit']<0)):raise ValueError('Invalid quota')
        q['remaining']=max(0,q['limit']-q['used']) if q['kind']=='limited' else None
        p=dict(q,credential=token_fingerprint(cfg),month=month,at=now,next_at=now+QUOTA_POLL,error=None)
        # A monthly-limit rejection can reflect a transient reservation. Respect
        # a five-minute cooldown even if a manual refresh claims remaining quota.
        old=provider_state(store)
        if same and old.get('blocked_until',0)>now:p['blocked_until']=old['blocked_until']
    except Exception as ex:
        p=dict(p if same else {},credential=token_fingerprint(cfg),month=month,next_at=now+QUOTA_RETRY,error='LINE枠取得失敗'+(' HTTP '+str(ex.code) if isinstance(ex,HTTPError) else ''))
    save_provider(store,p)
    return p

def provider_block(p,now):
    if p.get('error'):return p['error']
    expected=os.environ.get('FXII_LINE_EXPECTED_BOT_ID','').strip()
    if expected:
        if not re.fullmatch(r'U[0-9a-fA-F]{32}',expected):return 'LINE送信元固定設定不正'
        if p.get('account')!=hashlib.sha256(expected.encode()).hexdigest():return 'LINE送信元不一致・送信停止'
    if not p.get('at') or now-p['at']>QUOTA_POLL:return 'LINE送信枠未確認'
    if p.get('blocked_until',0)>now:return 'LINE側送信制限中（再確認待ち）'
    if p.get('kind')=='limited' and p.get('remaining',0)<=0:return 'LINE月間送信枠到達'
    return None

def local_block(d,m,t,n,category):
    if m>=MONTHLY_LIMIT:return 'Fx_II 月間送信枠到達'
    if category!='warning' and n>=MONTHLY_LIMIT-WARNING_RESERVE:return '重要警告用予約枠のみ残存'
    if category=='test' and t>=TEST_LIMIT:return 'Fx_II テスト専用1日送信枠到達'
    if category!='test' and d>=DAILY_LIMIT:return 'Fx_II 1日送信枠到達'
    return None

def finish(store,row,result,now,manual,p,day):
    attempts=row['attempts']+1
    state='accepted' if result=='accepted' else 'pending' if not manual and result=='retry' and attempts<3 else 'failed'
    detail=('LINE API受理成功。端末の受信を確認してください' if manual and state=='accepted' else '通信結果不明。時間を空けて再確認してください' if manual and result=='retry' else result)
    with store.connect() as db:
        db.execute('UPDATE line_outbox SET status=?,detail=?,next_at=? WHERE id=?',(state,detail,now+60*attempts,row['id']))
        # A rejection after an ambiguous earlier attempt cannot prove the earlier
        # attempt was not accepted. Release only unambiguous first rejects.
        if attempts==1 and re.fullmatch(r'HTTP (400|401|403|404|413|415|422|429)(?: .*)?',result):
            db.execute('DELETE FROM line_quota WHERE outbox_id=? AND day=?',(row['id'],day))
    if result in ('accepted','retry') and p.get('remaining') is not None:
        p['remaining']=max(0,p['remaining']-1)
    if result.startswith('HTTP 429'):
        p['blocked_until']=now+QUOTA_RETRY
        p['next_at']=now+QUOTA_RETRY
    if result in ('HTTP 401','HTTP 403'):
        p['error']='LINE認証・権限異常 '+result;p['next_at']=now+QUOTA_RETRY
    save_provider(store,p)
    return dict(status=state,detail=detail)

def test_send(store,send=None,now=None,reader=read_provider):
    cfg,error=config()
    if cfg is None:return dict(status='blocked',detail=error)
    if not SEND_LOCK.acquire(timeout=10):return dict(status='blocked',detail='送信処理中。少し時間を空けてください')
    try:
        now=time.time() if now is None else now
        day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
        p=sync_provider(store,cfg,now,reader)
        block=provider_block(p,now)
        if block:return dict(status='blocked',detail=block)
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            d,m,t,n=quota_counts(db,day)
            block=local_block(d,m,t,n,'test')
            if block:return dict(status='blocked',detail=block)
            fp=hashlib.sha256(b'manual-test').hexdigest()
            if db.execute('SELECT 1 FROM line_outbox WHERE fingerprint=? AND created>?',(fp,now-TEST_COOLDOWN)).fetchone():
                return dict(status='blocked',detail='テスト通知は30秒間隔で実行してください')
            enqueue(db,'テスト','manual-test','LINE通知の接続テストです。注文は発行していません。',now=now,force=True)
            row=db.execute('SELECT * FROM line_outbox WHERE id=last_insert_rowid()').fetchone()
            db.execute('INSERT INTO line_quota VALUES(?,?)',(row['id'],day))
            db.execute("UPDATE line_outbox SET status='sending',attempts=1,detail='直接テスト送信中' WHERE id=?",(row['id'],))
        try:result=(send or push)(cfg,row['body'],row['retry_key'])
        except Exception:result='retry'
        return finish(store,row,result,now,True,p,day)
    finally:SEND_LOCK.release()

def status(store):
    cfg,error=config()
    now=time.time();day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
    p=provider_state(store)
    if not cfg or p.get('credential')!=token_fingerprint(cfg) or p.get('month')!=day[:7]:p={}
    with store.connect() as db:
        row=db.execute("SELECT status,created,detail FROM line_outbox ORDER BY id DESC LIMIT 1").fetchone()
        counts={r[0]:r[1] for r in db.execute("SELECT status,COUNT(*) FROM line_outbox GROUP BY status")}
        d,m,t,n=quota_counts(db,day)
    # Only public quota fields, never credential/bot fingerprints.
    public={k:p.get(k) for k in ('kind','limit','used','remaining','at','error')}
    public['blocked']=provider_block(p,now)
    return dict(configured=cfg is not None,error=error,last=dict(row) if row else None,counts=counts,daily_used=d,monthly_used=m,test_used=t,test_limit=TEST_LIMIT,warning_reserve=WARNING_RESERVE,nonwarning_used=n,daily_limit=DAILY_LIMIT,monthly_limit=MONTHLY_LIMIT,provider=public)

def tick(store,send=push,now=None,reader=read_provider):
    if not SEND_LOCK.acquire(blocking=False):return
    try:return _tick(store,send,now,reader)
    finally:SEND_LOCK.release()

def _tick(store,send,now,reader):
    cfg,error=config()
    if cfg is None:return
    now=time.time() if now is None else now
    day=datetime.fromtimestamp(now,JST).strftime('%Y-%m-%d')
    p=sync_provider(store,cfg,now,reader)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE line_outbox SET status='expired',detail='期限切れ' WHERE status='pending' AND created<?",(now-TTL,))
        db.execute("UPDATE line_outbox SET status='failed',detail='前回終了時に送信結果不明' WHERE status='sending' AND created<?",(now-60,))
        if provider_block(p,now):return
        d,m,t,n=quota_counts(db,day)
        db.execute('CREATE TABLE IF NOT EXISTS line_binding (outbox_id INTEGER PRIMARY KEY,recipient TEXT NOT NULL)')
        binding=recipient_binding(cfg)
        db.execute("UPDATE line_outbox SET status='expired',detail='旧通知方式または送信先変更' WHERE status='pending' AND id NOT IN (SELECT outbox_id FROM line_binding WHERE recipient=?)",(binding,))
        from .gmail_notify import schema as gmail_schema
        gmail_schema(db)
        db.execute("UPDATE line_outbox SET status='gmail_unknown',detail='Gmail結果未確定' WHERE status='pending' AND id IN (SELECT g.outbox_id FROM gmail_items g JOIN gmail_log l ON l.id=g.batch_id WHERE l.status IN ('sending','unknown','accepted'))")
        from .notification_policy import active
        if active(db):
            db.execute("UPDATE line_outbox SET status='expired',detail='通知方式変更' WHERE status='pending' AND body NOT LIKE '【Fx_II ポジション変化】%'")
        row=None
        for candidate in db.execute("SELECT * FROM line_outbox WHERE status='pending' AND next_at<=? ORDER BY CASE WHEN body LIKE '【Fx_II 警告・異常】%' THEN 0 ELSE 1 END,id",(now,)):
            already=db.execute('SELECT 1 FROM line_quota WHERE outbox_id=? AND day=?',(candidate['id'],day)).fetchone()
            category='warning' if candidate['body'].startswith('【Fx_II 警告・異常】') else 'normal'
            if not already and local_block(d,m,t,n,category):continue
            row=candidate;break
        if row is None:return
        if row['attempts']==0 and category=='normal' and row['fingerprint']!=hashlib.sha256(b'manual-test').hexdigest() and now-row['created']>=60:
            members=[r for r in db.execute("SELECT * FROM line_outbox WHERE status='pending' AND attempts=0 AND next_at<=? AND id<>? AND body NOT LIKE '【Fx_II 警告・異常】%' AND fingerprint<>? AND id IN (SELECT outbox_id FROM line_binding WHERE recipient=?) AND id NOT IN (SELECT outbox_id FROM gmail_items) ORDER BY id LIMIT 4",(now,row['id'],hashlib.sha256(b'manual-test').hexdigest(),binding))]
            body=row['body'];ids=[]
            for member in members:
                if len(body)+len(member['body'])+2>1800:break
                body+='\n\n'+member['body'];ids.append(member['id'])
            if ids:
                db.execute('UPDATE line_outbox SET body=? WHERE id=?',(body,row['id']))
                for ident in ids:db.execute("UPDATE line_outbox SET status='aggregated',detail=? WHERE id=?",('parent:'+str(row['id']),ident))
                row=db.execute('SELECT * FROM line_outbox WHERE id=?',(row['id'],)).fetchone()
        if not already:db.execute('INSERT INTO line_quota VALUES(?,?)',(row['id'],day))
        db.execute("UPDATE line_outbox SET attempts=attempts+1,next_at=? WHERE id=?",(now+60,row['id']))
    try:result=send(cfg,row['body'],row['retry_key'])
    except Exception:result='retry'
    finish(store,row,result,now,False,p,day)

class Worker:
    def __init__(self,store):self.store=store;self.stop_event=threading.Event();self.thread=None;self.last_error=None;self.last_error_at=0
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
            try:
                from .notification_policy import active,tick_mail
                with self.store.connect() as db:primary=active(db)
                if primary:
                    tick_mail(self.store)
                    tick(self.store)
                    self.last_error=None
                    self.stop_event.wait(15)
                    continue
                tick(self.store)
                from .gmail_notify import fallback
                s=status(self.store)
                reason=s['provider'].get('blocked') or ('Fx_II LINE日間上限' if s['daily_used']>=s['daily_limit'] else 'Fx_II LINE月間上限' if s['monthly_used']>=s['monthly_limit'] else 'LINE送信失敗' if (s.get('last') or {}).get('status')=='failed' else None)
                if reason:
                    if SEND_LOCK.acquire(blocking=False):
                        try:fallback(self.store,reason)
                        finally:SEND_LOCK.release()
                self.last_error=None
            except Exception as ex:
                # Log exception class only, no raw credential-bearing text.
                kind=type(ex).__name__;now=time.time()
                if kind!=self.last_error or now-self.last_error_at>=900:
                    self.last_error=kind;self.last_error_at=now
                    try:self.store.event('WARN','line','Notification worker error: '+kind)
                    except Exception:pass
            self.stop_event.wait(15)

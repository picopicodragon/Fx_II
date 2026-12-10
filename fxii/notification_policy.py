"""Production Gmail-first policy. Independent durable queues; LINE only for verified position changes."""
import hashlib,json,math,time
from datetime import datetime
from . import gmail_notify as mail
from . import line_notify as line

KEY='notification_policy_v1'
POSITION='ポジション変化'
URGENT=(POSITION,'警告・異常','復旧','発注異常','重要ニュース')
def active(db):
    row=db.execute('SELECT value FROM kv WHERE key=?',(KEY,)).fetchone()
    return bool(row and row[0]=='gmail_primary')

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS primary_mail_outbox (
        id INTEGER PRIMARY KEY, created REAL NOT NULL, fingerprint TEXT NOT NULL,
        recipient TEXT NOT NULL, category TEXT NOT NULL, body TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', batch_id INTEGER)""")

def activate(store):
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        schema(db)
        # Old pending LINE messages must not escape the new policy.
        db.execute("UPDATE line_outbox SET status='expired',detail='通知方式変更' WHERE status='pending' AND body NOT LIKE '【Fx_II ポジション変化】%'")
        db.execute("UPDATE primary_mail_outbox SET status='unknown' WHERE status='sending'")
        db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(KEY,'gmail_primary'))

def enqueue_mail(db,category,key,body,now=None,force=False):
    cfg=mail.config()
    if not cfg and category not in URGENT:return False
    schema(db)
    now=time.time() if now is None else now
    fp=hashlib.sha256(key.encode()).hexdigest()
    binding=mail.gmail_binding(cfg) if cfg else 'unconfigured'
    if not force and db.execute('SELECT 1 FROM primary_mail_outbox WHERE recipient=? AND fingerprint=? AND created>?',(binding,fp,now-line.COOLDOWN)).fetchone():return False
    db.execute('INSERT INTO primary_mail_outbox(created,fingerprint,recipient,category,body,status) VALUES(?,?,?,?,?,?)',(now,fp,binding,category,'【Fx_II '+category+'】\n'+datetime.fromtimestamp(now,line.JST).strftime('%Y/%m/%d %H:%M JST')+'\n'+line.safe_text(body),'pending' if cfg else 'unconfigured'))
    return bool(cfg)

def event_hook(db,level,kind,message):
    from . import mail_details as detail
    if kind=='demo_order_alert':
        enqueue_mail(db,'発注異常','order-alert:'+line.safe_text(message),detail.order_alert(db,message),force=True)
        return
    notice=line.event_notice(level,kind,message)
    if notice:
        category,key,body=notice
        if category=='警告・異常':
            row=db.execute("SELECT value FROM kv WHERE key='demo_block_v2'").fetchone() if kind=='demo_execution_halt' else None
            body=detail.warning(level,kind,message,row[0] if row else None)
        elif category=='復旧':body=detail.recovery(message)
        enqueue_mail(db,category,key,body)
    elif kind in ('system','shutdown','multi_fundamental','multi_technical','settings','execution','demo_execution','feed_recovered','research_account_changed'):
        enqueue_mail(db,'稼働・分析',kind+':'+line.safe_text(message),line.safe_text(message))

def decision_hook(db,kind,signal,confidence,metadata):
    if metadata.get('mode')!='observation':return
    symbol=metadata.get('symbol')
    if symbol not in ('USDJPY','MXNJPY','AUDJPY','AUDUSD'):return
    typ=kind.split(':')[0]
    if typ not in ('technical','fundamental'):return
    key='mail_signal:'+str(metadata.get('account'))+':'+symbol+':'+typ
    old=db.execute('SELECT value FROM kv WHERE key=?',(key,)).fetchone()
    previous=old[0] if old else None
    db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,signal))
    if previous!=signal:
        enqueue_mail(db,'AI判断変化',key+':'+signal,symbol+' '+typ+' '+(previous or '未分析')+' → '+signal+' ('+str(round(confidence*100))+'%)')

def position_hook(db,s,positions,trades):
    """Only complete, verified broker snapshots; ignore P/L and swap mark changes."""
    if not active(db) or s.get('demo')!=1 or s.get('server')!='RakutenSecurities-Demo' or s.get('currency')!='JPY':return
    symbol=s['symbol']
    if symbol not in ('USDJPY','MXNJPY','AUDJPY','AUDUSD'):return
    current={}
    try:
        for p in positions:
            ticket=int(p['ticket'])
            v=[p['side'],float(p['lots']),float(p['sl']),float(p['tp'])]
            if ticket<=0 or p.get('magic')!=260112 or p.get('symbol')!=symbol or v[0] not in ('BUY','SELL') or v[1]<=0 or not all(math.isfinite(x) and x>=0 for x in v[1:]) or str(ticket) in current:return
            current[str(ticket)]=v
    except (ValueError,KeyError,TypeError,OverflowError):return
    key='notify_positions:'+json.dumps([s['account'],s['server'],symbol])
    row=db.execute('SELECT value FROM kv WHERE key=?',(key,)).fetchone()
    previous=json.loads(row[0]) if row else None
    # A disappearing ticket without fresh matching history is not a verified close.
    if previous is not None:
        closed={str(t['ticket']) for t in (trades or [])}
        for ticket in previous.keys()-current.keys():
            if ticket not in closed:current[ticket]=previous[ticket]
        changes=[]
        for ticket in sorted(current.keys()-previous.keys()):
            changes.append('新規保有 #'+ticket+' '+str(current[ticket]))
        for ticket in sorted(previous.keys()-current.keys()):
            changes.append('決済確認 #'+ticket)
        for ticket in sorted(current.keys()&previous.keys()):
            if current[ticket]!=previous[ticket]:changes.append('保有変更 #'+ticket+' '+str(previous[ticket])+' → '+str(current[ticket]))
        if changes:
            body=symbol+'\n'+'\n'.join(changes)
            from .mail_details import position_details
            enqueue_mail(db,POSITION,key,position_details(symbol,previous,current,positions,trades),force=True)
            if line.config()[0]:line.enqueue(db,POSITION,key,body,force=True)
            db.execute('INSERT INTO events(at,level,kind,message) VALUES(?,?,?,?)',(time.time(),'INFO','position_change',line.safe_text(body)))
    db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,json.dumps(current,sort_keys=True)))

def tick_mail(store,now=None,transport=None):
    cfg=mail.config()
    if cfg is None:return
    now=time.time() if now is None else now
    day=datetime.fromtimestamp(now,line.JST).strftime('%Y-%m-%d')
    binding=mail.gmail_binding(cfg)
    marks=','.join('?' for _ in URGENT)
    with mail.LOCK:
        with store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            schema(db);mail.schema(db)
            db.execute("UPDATE primary_mail_outbox SET status='expired' WHERE status='pending' AND (recipient<>? OR created<?)",(binding,now-86400))
            if mail.backoff(db,now):return
            pending=[dict(r) for r in db.execute(f"""SELECT * FROM primary_mail_outbox WHERE status='pending' AND recipient=? AND category IN ({marks})
                ORDER BY CASE category WHEN 'ポジション変化' THEN 0 WHEN '発注異常' THEN 1 ELSE 2 END,id LIMIT 10""",(binding,*URGENT))]
            if pending:
                kind='urgent'
                subject='【Fx_II】重要・取引通知'
                body='Fx_II 楽天デモ重要通知\n\n'+'\n\n'.join(r['body'] for r in pending)
            else:
                last=db.execute("SELECT MAX(at) FROM gmail_log WHERE kind='digest'").fetchone()[0]
                if last is not None and now-last<mail.DIGEST_SECONDS:return
                normal=f"status='pending' AND recipient=? AND category NOT IN ({marks})"
                args=(binding,*URGENT)
                first=db.execute('SELECT MIN(created) FROM primary_mail_outbox WHERE '+normal,args).fetchone()[0]
                if first is None or now-first<mail.DIGEST_SECONDS:return
                # One digest represents every included event through explicit
                # category counts. Full detail remains in the local journal.
                pending=[dict(r) for r in db.execute('SELECT id,category,body FROM primary_mail_outbox WHERE '+normal+' ORDER BY id',args)]
                counts={}
                for r in pending:counts[r['category']]=counts.get(r['category'],0)+1
                examples=pending[-10:]
                body='Fx_II 通常通知集約 / '+str(len(pending))+'件\n発報日時：'+datetime.fromtimestamp(now,line.JST).strftime('%Y/%m/%d %H:%M:%S JST')+'\n'+'\n'.join(k+': '+str(v)+'件' for k,v in sorted(counts.items()))+'\n\n直近詳細 '+str(len(examples))+'件\n'+'\n\n'.join(r['body'] for r in examples)
                if len(pending)>len(examples):body+='\n\nその他 '+str(len(pending)-len(examples))+'件。全履歴はローカルジャーナルを参照。'
                kind='digest';subject='【Fx_II】通常通知集約'
            batch=db.execute("INSERT INTO gmail_log(at,day,kind,status,detail) VALUES(?,?,?,'sending','結果未確定')",(now,day,kind)).lastrowid
            for r in pending:db.execute("UPDATE primary_mail_outbox SET status='sending',batch_id=? WHERE id=?",(batch,r['id']))
        for v in cfg:
            if v:body=body.replace(v,'[非表示]')
        try:result=(transport or mail.send)(cfg,body[:12000],subject)
        except Exception:result='unknown'
        with store.connect() as db:
            db.execute('UPDATE gmail_log SET status=?,detail=? WHERE id=?',(result,'Gmail重要通知' if kind=='urgent' else 'Gmail通常集約',batch))
            db.execute("UPDATE primary_mail_outbox SET status=? WHERE batch_id=?",('accepted' if result=='accepted' else 'unknown' if result=='unknown' else 'failed',batch))
        return result

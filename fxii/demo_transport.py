"""Demo transport rehearsal. No live or broker order dispatch until executor verified."""
import json, time, os
from .bridge import rows
SERVER='RakutenSecurities-Demo'
EXECUTOR_VERSION='1.020'
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')

def read_executor_heartbeat(path):
    """Only retry a read-only heartbeat on a possible Windows sharing conflict.
    No retry of command/lease publication or ambiguous broker outcome.
    Freshness and identity are validated after the final successful read.
    """
    for delay in (.05,.10,.20,.40,None):
        try:
            before=path.stat()
            data=rows(path)
            after=path.stat()
            if (before.st_mtime_ns,before.st_size)!=(after.st_mtime_ns,after.st_size):
                if delay is None:raise ValueError('Executor heartbeat changed during read')
            else:return data,after.st_mtime
        except PermissionError as ex:
            if getattr(ex,'winerror',None) not in (None,32,33) or delay is None:raise
        time.sleep(delay)

def evidence(engine,primary):
    if not primary:raise ValueError('Primary snapshot unavailable')
    if primary.get('demo')!=1 or primary.get('server')!=SERVER or primary.get('currency')!='JPY':raise ValueError('Rakuten JPY demo required')
    if primary.get('age_seconds',999)>35:raise ValueError('Primary snapshot stale')
    p=engine.bridge.path/'demo_v040'/'executor.csv'
    started=time.monotonic()
    r,mtime=read_executor_heartbeat(p)
    now=time.time()
    if primary.get('age_seconds',999)+time.monotonic()-started>35:raise ValueError('Primary snapshot stale after heartbeat read')
    if not -5<=now-mtime<=15:raise ValueError('Stale executor heartbeat')
    if len(r)!=1 or len(r[0])!=8:raise ValueError('Malformed executor heartbeat')
    a,s,t,enabled,allowed,count,version,currency=r[0]
    if (int(a),s,currency)!=(primary['account'],SERVER,'JPY') or abs(now-int(t))>15 or enabled not in ('0','1') or allowed not in ('0','1') or int(count)<0 or version not in ('1.000','1.010',EXECUTOR_VERSION):raise ValueError('Executor mismatch')
    return dict(connected=True,enabled=enabled=='1',trade_allowed=allowed=='1',orders=int(count),version=version)

def status(engine,primary):
    try:e=evidence(engine,primary)
    except (ValueError,OSError,TypeError,KeyError):e={'connected':False}
    with engine.store.connect() as db:
        orders=[dict(r) for r in db.execute('SELECT t.id,t.symbol,t.action,t.status,t.detail,t.ticket,EXISTS(SELECT 1 FROM demo_order_reviews r WHERE r.order_id=t.id AND r.account=t.account AND r.server=t.server AND r.ticket=t.ticket) AS reviewed FROM demo_transport t ORDER BY t.id DESC LIMIT 50')]
    mode=engine.store.get('demo_mode_v1','off')
    try:policy=json.loads(engine.store.get('demo_arm_v2','{}')).get('ranking_policy','verified_carry') if mode=='auto' else None
    except (ValueError,TypeError,AttributeError):policy=None
    from .manual_swap import current_record,expiry_jst,DAILY_BASES,next_rollover,JST,VALIDITY_HOURS
    from datetime import datetime
    now=time.time()
    saved=current_record(engine.store,primary,now)
    ref=saved['value'] if saved else None
    manual_ready=bool(ref and ref['basis'] in DAILY_BASES)
    return dict(manual_swap_validity_hours=VALIDITY_HOURS,manual_swap_expires_at_jst=expiry_jst(saved),manual_swap_next_rollover_jst=datetime.fromtimestamp(next_rollover(now),JST).isoformat(),manual_swap_ready=manual_ready,manual_swap_date=ref['date'] if ref else None,manual_swap_basis=ref['basis'] if ref else None,ranking_policy=policy,mode='auto' if mode=='auto' else 'protocol_rehearsal',execution_enabled=mode=='auto' and (policy!='manual_swap_trial' or manual_ready) and os.environ.get('FXII_DEMO_EXECUTION')=='1' and e.get('version')==EXECUTOR_VERSION and e.get('enabled') is True and e.get('trade_allowed') is True,executor=e,orders=orders,process_opt_in=os.environ.get('FXII_DEMO_EXECUTION')=='1',blocked=engine.store.get('demo_block_v2',''),ranking=json.loads(engine.store.get('demo_rank_v1','{}')),required_version=EXECUTOR_VERSION)

def stop(engine):
    engine.store.set('strategy_research_enabled_v1','false')
    engine.store.set('paper_enabled_v1','false')
    engine.store.set('comparison_enabled_v1','false')
    engine.store.set('demo_mode_v1','off')
    p=engine.bridge.path/'demo_v040'/'arm.txt'
    p.unlink(missing_ok=True)

def reconcile(store,account,server,order_id,*,ticket,verified):
    """Record operator-reviewed outcome, never resend an ambiguous order."""
    if verified is not True or server!=SERVER or type(account)!=int or account<=0:raise ValueError('Explicit verified demo identity required')
    if ticket is not None and (type(ticket)!=int or ticket<=0):raise ValueError('Invalid ticket')
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        r=db.execute('SELECT * FROM demo_transport WHERE id=? AND account=? AND server=?',(order_id,account,server)).fetchone()
        if not r or r['status']!='unknown':raise ValueError('Unknown unresolved order required')
        db.execute('UPDATE demo_transport SET status=?,ticket=?,detail=? WHERE id=?',('reconciled',ticket,'Operator reviewed MT4 account history',order_id))

def revoke(engine):
    engine.store.set('demo_mode_v1','off')
    (engine.bridge.path/'demo_v040'/'arm.txt').unlink(missing_ok=True)

def atomic(path, line):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',encoding='ascii') as fh:
        fh.write(line);fh.flush();os.fsync(fh.fileno())
    os.replace(tmp,path)

def poll(engine):
    now=time.time();uncertain=False;alerts=[];uncertain_reason=None
    with engine.store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        pending=db.execute("SELECT * FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchall()
        if not pending:return
        try:
            rr=rows(engine.bridge.path/'demo_v040'/'ack.csv')
            if len(rr)!=1 or len(rr[0])!=7:raise ValueError('ACK format')
            ident,account,server,action,code,ticket,at=rr[0]
            ident,account,ticket,at=map(int,(ident,account,ticket,at))
        except (ValueError,OSError,TypeError):ident=None
        for r in pending:
            if ident==r['id'] and account==r['account'] and server==r['server'] and action==r['action'] and r['created']-2<=at<=now+5:
                p=json.loads(r['payload'])
                state='acknowledged' if code=='OK' and ticket>0 and (action=='OPEN' or ticket==p.get('ticket')) else 'rejected' if code.startswith('REJECT_') and ticket==0 else 'unknown'
                # MT4 ERR_REQUOTE is a definitive OPEN rejection, not a timeout.
                # Legacy unknown orders require separate evidence-based review.
                if r['status']=='sent' and action=='OPEN' and code=='UNCERTAIN_138' and ticket==0 and at<=r['expires']:
                    state='rejected'
                db.execute('UPDATE demo_transport SET status=?,detail=?,ticket=? WHERE id=?',(state,code,ticket or None,r['id']))
                uncertain=uncertain or state=='unknown'
                if state=='unknown':uncertain_reason=f"{r['symbol']} order #{r['id']}: unknown ({code}); review required"
                if state in ('rejected','unknown') and r['status']!=state:alerts.append(f"{r['symbol']} order #{r['id']}: {state} ({code})")
            elif now>r['expires']+10 or r['status']=='unknown':
                if r['status']!='unknown':db.execute("UPDATE demo_transport SET status='unknown',detail='Unconfirmed; never resend' WHERE id=?",(r['id'],))
                uncertain=True
                uncertain_reason=f"{r['symbol']} order #{r['id']}: unknown ({r['detail'] or 'Unconfirmed'}); review required"
                if r['status']!='unknown':alerts.append(f"{r['symbol']} order #{r['id']}: unknown")
    if uncertain:
        revoke(engine)
        engine.store.set('demo_block_v2',uncertain_reason or 'Unknown order result; review required')
    elif alerts:engine.store.set('demo_block_v2',alerts[-1])
    for alert in alerts:engine.store.event('WARN','demo_order_alert',alert)

def submit(engine,primary,symbol,action,payload,decision_id=None):
    """Internal trusted plan only; never call with arbitrary HTTP payload."""
    if os.environ.get('FXII_DEMO_EXECUTION')!='1' or engine.store.get('demo_mode_v1','off') not in ('manual','auto'):raise ValueError('Demo transport locked')
    e=evidence(engine,primary)
    if e['version']!=EXECUTOR_VERSION or not e['enabled'] or not e['trade_allowed']:raise ValueError('Executor not enabled')
    if symbol not in SYMBOLS or action not in ('OPEN','CLOSE'):raise ValueError('Invalid action')
    if action=='OPEN' and e['orders']!=0:raise ValueError('Flat account required')
    manual_expiry=None
    if action=='OPEN':
        policy=json.loads(engine.store.get('demo_arm_v2','{}')).get('ranking_policy','verified_carry')
        ranking=payload.get('ranking',{})
        if policy=='manual_swap_trial' or ranking.get('ranking_policy')=='manual_swap_trial':
            from .manual_swap import current_record,DAILY_BASES
            saved=current_record(engine.store,primary)
            if policy!='manual_swap_trial' or ranking.get('ranking_policy')!=policy or not saved or saved['value']['basis'] not in DAILY_BASES or ranking.get('operator_reference')!=saved['value']:
                raise ValueError('Manual swap dispatch reference mismatch')
            manual_expiry=saved['expires_at']
    if action=='CLOSE' and e['orders']!=1:raise ValueError('Single owned position required')
    now=time.time();account=primary['account'];root=engine.bridge.path/'demo_v040'
    if manual_expiry is not None and now+15>=manual_expiry:raise ValueError('Manual swap reference expires within order lease')
    wire_loss=payload.get('loss',0);wire_notional=payload.get('notional',0)
    if action=='OPEN':
        from .dispatch_envelope import wire_limits
        wire_loss,wire_notional=wire_limits(symbol,payload)
    secret=engine.bridge.token()
    if len(secret)!=64 or any(c not in '0123456789abcdefABCDEF' for c in secret):raise ValueError('Invalid token')
    with engine.store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM demo_transport WHERE status IN ('publishing','sent','unknown')").fetchone():raise ValueError('Unresolved request')
        if action=='OPEN':
            from .demo_review import blocked
            if blocked(db):raise ValueError('Previous order requires reconciliation')
        if action=='OPEN' and (type(decision_id)!=int or decision_id<=0):raise ValueError('Decision required')
        if decision_id is not None and db.execute('SELECT 1 FROM demo_transport WHERE account=? AND server=? AND symbol=? AND decision_id=?',(account,SERVER,symbol,decision_id)).fetchone():raise ValueError('Decision already consumed')
        i=db.execute('INSERT INTO demo_transport(account,server,symbol,action,decision_id,created,expires,status,payload) VALUES(?,?,?,?,?,?,?,?,?)',(account,SERVER,symbol,action,decision_id,now,now+15,'publishing',json.dumps(payload,allow_nan=False))).lastrowid
    try:
        atomic(root/'arm.txt',f'{account}|{SERVER}|{int(now+15)}\n')
        fields=[i,secret,account,SERVER,symbol,action,payload.get('side','NONE'),payload.get('lots',0),payload.get('sl',0),payload.get('tp',0),payload.get('ticket',0),wire_loss,payload.get('equity',0),wire_notional,int(now+15)]
        atomic(root/'command.csv','|'.join(map(str,fields))+'\n')
        with engine.store.connect() as db:db.execute("UPDATE demo_transport SET status='sent' WHERE id=? AND status='publishing'",(i,))
    except Exception:
        with engine.store.connect() as db:db.execute("UPDATE demo_transport SET status='unknown',detail='Publish uncertain' WHERE id=?",(i,))
        revoke(engine);raise
    return i

"""Read-only acquired MT4 close history and independently recorded demo requests."""
import json,math,time
from .mail_details import ACK
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')

def identity(q,symbol):
    if not q or q.get('symbol')!=symbol or q.get('demo')!=1 or q.get('server')!='RakutenSecurities-Demo' or q.get('currency')!='JPY' or type(q.get('account')) is not int or q['account']<=0 or not 0<=q['age_seconds']<=35:
        raise ValueError('Unverified demo identity')
    return q['account'],q['server']

def report(store,bridges,symbol='ALL',closed_offset=0,order_offset=0,limit=100):
    out=dict(symbol=symbol,as_of=time.time(),account_ready=False,closed=[],orders=[],closed_count=0,order_count=0,history_at={},clock_offsets={},closed_offset=closed_offset,order_offset=order_offset,limit=limit)
    try:key=identity(bridges['USDJPY'].snapshot(),'USDJPY')
    except (ValueError,OSError,KeyError,TypeError,AttributeError):return out
    selected=SYMBOLS if symbol=='ALL' else (symbol,)
    where='account=? AND server=? AND symbol IN ('+','.join('?' for _ in selected)+')'
    args=(*key,*selected)
    with store.connect() as db:
        db.execute('BEGIN')  # consistent count and page snapshot
        out['closed_count']=db.execute('SELECT COUNT(*) FROM pair_trades WHERE '+where,args).fetchone()[0]
        out['order_count']=db.execute('SELECT COUNT(*) FROM demo_transport WHERE '+where,args).fetchone()[0]
        out['closed']=[dict(r) for r in db.execute('SELECT symbol,ticket,side,lots,open_price,close_price,pnl,swap,commission,net,open_time,close_time FROM pair_trades WHERE '+where+' ORDER BY close_time DESC,ticket DESC,symbol LIMIT ? OFFSET ?',(*args,limit,closed_offset))]
        for s in selected:
            h=db.execute('SELECT value FROM kv WHERE key=?',('pair_history:'+json.dumps((*key,s)),)).fetchone()
            try:out['history_at'][s]=float(h[0]) if h and math.isfinite(float(h[0])) else None
            except (ValueError,TypeError):out['history_at'][s]=None
        for row in db.execute('SELECT id,symbol,action,status,detail,ticket,created,decision_id,payload FROM demo_transport WHERE '+where+' ORDER BY created DESC,id DESC LIMIT ? OFFSET ?',(*args,limit,order_offset)):
            r=dict(row)
            try:p=json.loads(r.pop('payload'))
            except (ValueError,TypeError):p={}
            if not isinstance(p,dict):p={}
            r['side']=p.get('side') if p.get('side') in ('BUY','SELL') else None
            for k in ('lots','sl','tp'):
                v=p.get(k);r[k]=v if type(v) in (int,float) and math.isfinite(v) and v>0 else None
            # Local detail is not a raw payload dump. Only known response codes
            # or known transport/reconciliation descriptions are exported.
            detail=r.pop('detail')
            r['detail']=detail if detail in ACK or detail in ('OK','Unconfirmed; never resend','Publish uncertain','Operator reviewed MT4 account history') or (isinstance(detail,str) and detail.startswith('UNCERTAIN_') and detail[10:].isdigit() and len(detail)<=20) else None
            r['detail_ja']=ACK.get(detail)
            r['decision']=None
            if r['decision_id'] is not None:
                d=db.execute('SELECT at,signal,confidence,explanation,metadata FROM decisions WHERE id=?',(r['decision_id'],)).fetchone()
                if d:
                    try:m=json.loads(d['metadata'])
                    except (ValueError,TypeError):m={}
                    if isinstance(m,dict) and (m.get('account'),m.get('server'),m.get('symbol'),m.get('mode'))==(*key,r['symbol'],'observation'):
                        r['decision']=dict(at=d['at'],signal=d['signal'],confidence=d['confidence'],reason=str(d['explanation'])[:500])
            out['orders'].append(r)
    # Clock offsets are current estimates only; never borrow another account's clock.
    for s in selected:
        try:
            b=bridges[s]
            if identity(b.snapshot(),s)==key:
                offset=b.clock_offset(key[0])
                if type(offset) in (int,float) and math.isfinite(offset):out['clock_offsets'][s]=offset
        except (ValueError,OSError,KeyError,TypeError,AttributeError):pass
    try:
        if identity(bridges['USDJPY'].snapshot(),'USDJPY')!=key:raise ValueError('Account changed')
    except (ValueError,OSError,KeyError,TypeError,AttributeError):
        out.update(closed=[],orders=[],closed_count=0,order_count=0,history_at={},clock_offsets={})
        return out
    out['account_ready']=True
    return out

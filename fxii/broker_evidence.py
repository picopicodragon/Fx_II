"""Read-only broker margin evidence and optional AUDUSD diagnostic feed."""
import math,time
from .bridge import Bridge, rows, STATE_FIELDS,FLOATS,INTS
from .execution_plan import Contract

def margin(bridge,q,now=None):
    now=time.time() if now is None else now
    path=bridge.path/'margin.csv'
    if now-path.stat().st_mtime>35 or path.stat().st_mtime>now+5:raise ValueError('Stale margin file')
    rr=rows(path)
    if len(rr)!=1 or len(rr[0])!=14:raise ValueError('Invalid margin evidence')
    a,s,sym,at,cur,lot,free,buy,sell,be,se,n,lev,reported=rr[0]
    lot,free,buy,sell,reported=map(float,(lot,free,buy,sell,reported))
    if (int(a),s,sym,cur)!=(q['account'],q['server'],q['symbol'],'JPY') or q['demo']!=1 or abs(now-int(at))>35:raise ValueError('Margin identity/time mismatch')
    if int(be) or int(se) or int(n)!=0 or int(lev)<=0:raise ValueError('Margin probe not flat or unsuccessful')
    if not all(math.isfinite(v) and v>0 for v in (lot,free,buy,sell,reported)) or not math.isclose(lot,q['min_lot'],rel_tol=1e-8):raise ValueError('Invalid margin values')
    per=max(free-buy,free-sell)/lot
    if per<=0 or not math.isclose(per,reported,rel_tol=.10):raise ValueError('Margin cross-check mismatch')
    return dict(per_lot_jpy=per,probe_lot=lot,account_leverage=int(lev),at=int(at),verified=True)

def contract_from(bridge,q,usd=None):
    if q['age_seconds']>35 or q['quote_age_seconds']>120:raise ValueError('Stale quote')
    m=margin(bridge,q)
    conversion=1.;age=0.
    if q['symbol']=='AUDUSD':
        if not usd or (usd['account'],usd['server'],usd['symbol'],usd['demo'])!=(q['account'],q['server'],'USDJPY',1) or usd['age_seconds']>35:raise ValueError('USD conversion unavailable')
        conversion=usd['ask'];age=usd['quote_age_seconds']
    c=Contract(q['symbol'],q['bid'],q['ask'],q['contract_size'],q['tick_price_size'],q['tick_value'],q['min_lot'],q['max_lot'],q['lot_step'],conversion,q['quote_age_seconds'],age,m['per_lot_jpy'],q['stop_level']*q['point'])
    c.validate()
    return c

class AUDUSDObserver(Bridge):
    def snapshot(self):
        p=self.path/'state.csv'
        if not p.exists():return None
        rr=rows(p)
        if len(rr)!=1 or len(rr[0])!=len(STATE_FIELDS):raise ValueError('Invalid AUDUSD state')
        q=dict(zip(STATE_FIELDS,rr[0]))
        for k in FLOATS:q[k]=float(q[k])
        for k in INTS:q[k]=int(q[k])
        if not all(math.isfinite(q[k]) for k in FLOATS) or q['symbol']!='AUDUSD' or q['demo']!=1 or q['currency']!='JPY' or q['magic']!=260112 or q['trade_allowed']!=0 or not 0<q['bid']<q['ask'] or q['quote_epoch']<0:raise ValueError('Invalid AUDUSD envelope')
        q['age_seconds']=max(0,time.time()-p.stat().st_mtime)
        q['quote_age_seconds']=q['age_seconds']+q['quote_epoch']
        return q
    def write_command(self,*a,**kw):raise RuntimeError('Read-only AUDUSD')
    def token(self):raise RuntimeError('Read-only AUDUSD')
    def ack(self):return None

def diagnostics(engine):
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    bridges=dict(engine.bridges())
    bridges['AUDUSD']=AUDUSDObserver(engine.bridge.path/'observe'/'AUDUSD')
    out={}
    for symbol,b in bridges.items():
        try:
            q=b.snapshot()
            if not q or not primary or (q['account'],q['server'])!=(primary['account'],primary['server']):raise ValueError('Feed missing or identity mismatch')
            c=contract_from(b,q,primary)
            out[symbol]=dict(ready=True,bid=c.bid,ask=c.ask,margin_per_lot_jpy=c.margin_per_lot_jpy,conversion=c.quote_to_jpy,quote_age=c.quote_age)
        except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:out[symbol]=dict(ready=False,reason=str(ex))
    return out

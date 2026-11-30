"""Read-only broker margin evidence and optional AUDUSD diagnostic feed."""
import math,time
from .bridge import Bridge, rows, STATE_FIELDS,FLOATS,INTS
from .execution_plan import Contract, positive, nonnegative

def margin(bridge,q,now=None):
    now=time.time() if now is None else now
    path=bridge.path/'margin.csv'
    if not path.is_file():raise ValueError('Margin evidence unavailable')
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

from .portfolio import Observer

class AUDUSDObserver(Observer):
    symbol='AUDUSD'
    def __init__(self,directory):Bridge.__init__(self,directory)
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
        q['spread_pips']=(q['ask']-q['bid'])/.0001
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


class MarkQuote:
    """Independent quote validation for paper exits; margin cannot block protection."""
    def __init__(self,q,usd=None):
        self.symbol=q['symbol'];self.bid=q['bid'];self.ask=q['ask'];self.size=q['contract_size']
        self.age=q['age_seconds'];self.quote_age=q['quote_age_seconds']
        self.tick=q['tick_price_size'];self.tick_value=q['tick_value']
        self.quote_to_jpy=1.;self.conversion_age=0.
        if q.get('demo')!=1 or q.get('currency')!='JPY':raise ValueError('Wrong account currency or type')
        if self.symbol=='AUDUSD':
            if not usd or (usd['account'],usd['server'],usd['symbol'],usd['demo'])!=(q['account'],q['server'],'USDJPY',1) or usd['age_seconds']>35:raise ValueError('USD conversion unavailable')
            self.quote_to_jpy=usd['ask'];self.conversion_age=usd['quote_age_seconds']
        self.validate()
    def validate(self):
        from .execution_plan import CAPS
        if self.symbol not in CAPS:raise ValueError('Unsupported symbol')
        for n in (self.bid,self.ask,self.size,self.tick,self.tick_value,self.quote_to_jpy):positive(n)
        for n in (self.age,self.quote_age,self.conversion_age):nonnegative(n)
        if self.age>35 or max(self.quote_age,self.conversion_age)>120 or self.ask<=self.bid:raise ValueError('Stale or invalid exit quote')
        if not math.isclose(self.tick_value,self.size*self.tick*self.quote_to_jpy,rel_tol=.02):raise ValueError('Tick value mismatch')

def audusd_carry(q,usd):
    """Estimate ordinary daily JPY cash; unknown zero or unsupported unit stays unknown."""
    if not q or not usd:return {'verified':False,'reason':'Missing conversion quote'}
    try:
        c=MarkQuote(q,usd)
        kind=q['swap_type'];size=c.size
        if kind not in (0,1,3):raise ValueError('Unsupported swap unit')
        def conv(value):
            if not math.isfinite(value):raise ValueError('Invalid swap')
            fx=usd['bid'] if value>=0 else usd['ask']
            if kind==0:return value*q['point']*size*fx
            if kind==1:return value*(q['bid'] if value>=0 else q['ask'])*fx
            if q['margin_currency']=='JPY':return value
            if q['margin_currency']=='USD':return value*fx
            if q['margin_currency']=='AUD':return value*(q['bid'] if value>=0 else q['ask'])*fx
            raise ValueError('Unknown swap currency')
        buy,sell=map(conv,(q['swap_long'],q['swap_short']))
        if max(abs(buy),abs(sell))>size*q['bid']*usd['bid']*.001:raise ValueError('Swap anomaly')
        return dict(verified=True,settlement_verified=False,zero_unverified=buy==sell==0,currency='JPY',buy_per_lot_day=buy,sell_per_lot_day=sell,buy_per_10000_day=buy*10000/size,sell_per_10000_day=sell*10000/size,contract_size=size,point=q['point'])
    except (ValueError,KeyError,TypeError,OverflowError) as ex:return dict(verified=False,reason=str(ex))

def inspect_audusd(bridge,primary):
    from .monitor import FRAMES,metrics
    from .candle_freshness import fresh
    out=dict(symbol='AUDUSD',risk_pct_plan=1.,execution_enabled=False,ready=False,frames={})
    try:
        q=bridge.snapshot()
        if not q or not primary or (q['account'],q['server'])!=(primary['account'],primary['server']):raise ValueError('AUDUSD feed unavailable or mismatched')
        MarkQuote(q,primary)
        q['spread_pips']=(q['ask']-q['bid'])/.0001
        out['quote']={k:q[k] for k in ('bid','ask','spread_pips','contract_size','point','tick_value','tick_price_size','lot_step','min_lot','max_lot','swap_type','swap_long','swap_short','margin_currency','age_seconds')}
        out['quote_age_seconds']=q['quote_age_seconds'];out['bridge_age_seconds']=q['age_seconds']
        out['carry']=audusd_carry(q,primary)
        out['swap_diagnostic']=dict(raw_long=q['swap_long'],raw_short=q['swap_short'],raw_type=q['swap_type'],zero_unverified=q['swap_long']==q['swap_short']==0,settlement_verified=False)
        for tf,seconds in FRAMES.items():
            b=bridge.bars(tf)
            if fresh(bridge,q,b,seconds):out['frames'][tf]=metrics(b)
        out['positions']=bridge.positions()
        out['ready']=len(out['frames'])==len(FRAMES)
        if not out['ready']:out['error']='AUDUSD closed candles incomplete'
    except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:out['error']=str(ex)
    return out

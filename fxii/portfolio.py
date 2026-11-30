"""Phase-one read-only multi-pair inspection; no order route for added symbols."""
import math,time
from .bridge import Bridge,rows,STATE_FIELDS,FLOATS,INTS
from .units import contract,SYMBOLS
from .monitor import carry,metrics,FRAMES
from .candle_freshness import fresh
from .config import shared
RISK_PCT={'USDJPY':1.0,'MXNJPY':.5,'AUDJPY':1.0,'AUDUSD':1.0}
PORTFOLIO_CAP=3.0

class Observer(Bridge):
    def __init__(self,symbol,directory=None):
        if symbol not in ('MXNJPY','AUDJPY'):raise ValueError('Unsupported observer symbol')
        self.symbol=symbol
        super().__init__(directory or shared()/'observe'/symbol)
    def snapshot(self):
        p=self.path/'state.csv'
        if not p.exists():return None
        rr=rows(p)
        if len(rr)!=1 or len(rr[0])!=len(STATE_FIELDS):raise ValueError('Incomplete observer contract metadata')
        s=dict(zip(STATE_FIELDS,rr[0]))
        for k in FLOATS:s[k]=float(s[k])
        for k in INTS:s[k]=int(s[k])
        if not all(math.isfinite(s[k]) for k in FLOATS):raise ValueError('Nonfinite observer state')
        if s['symbol']!=self.symbol or s['demo']!=1 or s['account']<=0 or s['magic']!=260112 or s['trade_allowed']!=0 or not 0<s['bid']<s['ask'] or s['quote_epoch']<0:raise ValueError('Invalid observer envelope')
        contract(s)
        s['age_seconds']=max(0,time.time()-p.stat().st_mtime)
        s['quote_age_seconds']=s['quote_epoch']+s['age_seconds']
        s['spread_pips']=(s['ask']-s['bid'])/.01
        return s
    def positions(self):
        p=self.path/'positions.csv'
        if not p.exists() or time.time()-p.stat().st_mtime>40:raise ValueError('Observer position feed missing/stale')
        result=[]
        for r in rows(p):
            if not r:continue
            if len(r)!=11:raise ValueError('Incomplete observer position')
            ticket,side,lots,price,sl,tp,swap,pnl,opened,magic,symbol=r
            if symbol!=self.symbol or int(magic)!=260112 or side not in ('BUY','SELL'):raise ValueError('Unexpected observer position')
            q=dict(ticket=int(ticket),side=side,lots=float(lots),price=float(price),sl=float(sl),tp=float(tp),swap=float(swap),pnl=float(pnl),opened=int(opened),magic=int(magic),symbol=symbol)
            if q['ticket']<=0 or q['lots']<=0 or not all(math.isfinite(q[k]) for k in ('lots','price','sl','tp','swap','pnl')):raise ValueError('Invalid observer position')
            result.append(q)
        return result
    def write_command(self,*a,**kw):raise RuntimeError('Read-only observer')
    def token(self):raise RuntimeError('Read-only observer')
    def ack(self):return None

def inspect(bridge,account=None,server=None):
    symbol=getattr(bridge,'symbol','USDJPY')
    out={'symbol':symbol,'risk_pct_plan':RISK_PCT[symbol],'execution_enabled':False,'ready':False,'frames':{}}
    try:
        s=bridge.snapshot()
        if not s:raise ValueError('Waiting for observer feed')
        if account is None or s['account']!=account or s['server']!=server:raise ValueError('Account/server mismatch or primary feed unavailable')
        out['quote_age_seconds']=s['quote_age_seconds'];out['bridge_age_seconds']=s['age_seconds']
        if s['age_seconds']>35 or s['quote_age_seconds']>120:raise ValueError('Stale quote')
        contract(s)
        out['quote']={k:s[k] for k in ('bid','ask','spread_pips','contract_size','point','tick_value','tick_price_size','lot_step','min_lot','max_lot','swap_type','swap_long','swap_short','margin_currency','age_seconds')}
        out['carry']=carry(s)
        out['swap_diagnostic']=dict(raw_long=s['swap_long'],raw_short=s['swap_short'],raw_type=s['swap_type'],zero_unverified=s['swap_long']==0 and s['swap_short']==0,settlement_verified=False)
        for tf,seconds in FRAMES.items():
            b=bridge.bars(tf)
            if fresh(bridge,s,b,seconds):
                out['frames'][tf]=metrics(b)
        out['positions']=bridge.positions()
        out['ready']=out['carry']['verified'] and len(out['frames'])==len(FRAMES)
        if not out['ready']:out['error']='Waiting for complete candles / verified swap units'
    except (ValueError,OSError,KeyError,TypeError,OverflowError) as ex:out['error']=str(ex)
    return out

def overview(primary):
    try:s=primary.snapshot()
    except (ValueError,OSError):s=None
    account=s['account'] if s else None
    server=s['server'] if s else None
    return {'phase':'observation_only','portfolio_cap_pct_plan':PORTFOLIO_CAP,'pairs':[inspect(primary,account,server)]+[inspect(Observer(symbol,primary.path/'observe'/symbol),account,server) for symbol in ('MXNJPY','AUDJPY')]}

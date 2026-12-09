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
        out['candle_diagnostics']={}
        for tf,seconds in FRAMES.items():
            b=bridge.bars(tf)
            ok=fresh(bridge,s,b,seconds)
            out['candle_diagnostics'][tf]=dict(count=len(b),age_seconds=s['epoch']-b[-1]['t'] if b else None,fresh=ok)
            if ok:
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


def position_overview(bridges,state=None):
    """Current managed positions, independent of indicator/carry readiness.

    Do not infer zero from missing feeds, stale quotes or account identity
    changes. MT4 P/L excludes order swap, consistent with asset history.
    """
    symbols=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
    def missing(symbol):
        return dict(symbol=symbol,status='unavailable',buy=None,sell=None,floating=None,quote=None,technical=None,fundamental=None)
    def ident(q,symbol):
        if not q or q.get('demo')!=1 or q.get('server')!='RakutenSecurities-Demo' or q.get('currency')!='JPY' or q.get('symbol')!=symbol or type(q.get('account')) is not int or q['account']<=0:
            raise ValueError('Invalid demo identity')
        if not 0<=q['age_seconds']<=35:
            raise ValueError('Stale observer identity')
        return (q['account'],q['server'],q['currency'])
    def fresh_quote(q):
        if not 0<=q['quote_age_seconds']<=120 or not 0<q['bid']<q['ask'] or not all(math.isfinite(q[k]) for k in ('bid','ask')):
            raise ValueError('Stale or invalid quote')
    result={s:missing(s) for s in symbols}
    try:
        primary=bridges['USDJPY'];key=ident(primary.snapshot(),'USDJPY')
        tickets=set()
        for s in symbols:
            try:
                b=bridges[s];q=b.snapshot()
                if ident(q,s)!=key:raise ValueError('Account mismatch')
                fresh_quote(q)
                try:positions=b.positions()
                except (ValueError,OSError,KeyError,TypeError,AttributeError):positions=None
                last=b.snapshot()
                if ident(last,s)!=key:raise ValueError('Account changed')
                fresh_quote(last)
                result[s]['quote']=dict(bid=last['bid'],ask=last['ask'],spread_pips=(last['ask']-last['bid'])/(.0001 if s=='AUDUSD' else .01),age_seconds=last['quote_age_seconds'])
                if not isinstance(positions,list):continue
                local=set();buy=sell=floating=0.
                for p in positions:
                    if (p['symbol']!=s or p['magic']!=260112 or p['side'] not in ('BUY','SELL') or
                        type(p['ticket']) is not int or p['ticket']<=0 or p['ticket'] in local or
                        type(p['lots']) not in (int,float) or not math.isfinite(p['lots']) or p['lots']<=0 or
                        type(p['pnl']) not in (int,float) or not math.isfinite(p['pnl'])):
                        raise ValueError('Invalid position data')
                    local.add(p['ticket'])
                    if p['side']=='BUY':buy+=p['lots']
                    else:sell+=p['lots']
                    floating+=p['pnl']
                if not all(math.isfinite(x) for x in (buy,sell,floating)):raise ValueError('Invalid aggregate')
                if tickets & local:
                    # Inconsistent cross-symbol ticket evidence: suppress all totals.
                    raise ArithmeticError('Duplicate account ticket')
                tickets.update(local)
                result[s].update(status='observed',buy=buy,sell=sell,floating=floating)
            except (ValueError,OSError,KeyError,TypeError,AttributeError):
                continue
        if ident(primary.snapshot(),'USDJPY')!=key:raise ValueError('Account changed')
        if isinstance(state,dict) and (state.get('account'),state.get('server'))==key[:2]:
            for s in symbols:
                for kind in ('technical','fundamental'):
                    d=state.get('pairs',{}).get(s,{}).get(kind)
                    if isinstance(d,dict) and d.get('signal') in ('BUY','SELL','HOLD','KEEP','CLOSE') and type(d.get('confidence')) in (int,float) and 0<=d['confidence']<=1 and type(d.get('at')) in (int,float) and math.isfinite(d['at']) and 0<d['at']<=time.time()+5:
                        result[s][kind]={k:d[k] for k in ('signal','confidence','at')}
    except (ValueError,OSError,KeyError,TypeError,AttributeError,ArithmeticError):
        result={s:missing(s) for s in symbols}
    rows=[result[s] for s in symbols]
    complete=sum(r['status']=='observed' for r in rows)
    total={k:sum(r[k] for r in rows) if complete==4 else None for k in ('buy','sell','floating')}
    return dict(as_of=time.time(),pairs=rows,complete_count=complete,expected_pairs=4,total=total,
                currency='JPY',scope='Fx_II managed four pairs, price P/L excludes order swap')

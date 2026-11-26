"""Account/server/symbol scoped observations. Legacy history is never relabelled."""
import math,time
from .bridge import rows

def read_history(bridge,symbol):
    p=bridge.path/'history.csv'
    if not p.exists() or time.time()-p.stat().st_mtime>180:return None
    result=[]
    for r in rows(p):
        if not r:continue
        if len(r)!=12:raise ValueError('Incomplete history row')
        ticket,side,lots,op,cp,pnl,swap,commission,opened,closed,magic,sym=r
        if sym!=symbol or int(magic)!=260112 or side not in ('BUY','SELL'):raise ValueError('Wrong history symbol')
        v=list(map(float,(lots,op,cp,pnl,swap,commission)))
        if not all(map(math.isfinite,v)) or v[0]<=0 or int(ticket)<=0 or int(closed)<=int(opened):raise ValueError('Invalid history row')
        result.append(dict(ticket=int(ticket),side=side,lots=v[0],open_price=v[1],close_price=v[2],pnl=v[3],swap=v[4],commission=v[5],net=sum(v[3:]),open_time=int(opened),close_time=int(closed)))
    return result

def same_account(s,primary,symbol):
    return bool(s and primary and s['account']==primary['account'] and s['server']==primary['server'] and s['symbol']==symbol and s['demo']==1 and s['age_seconds']<=35 and s['quote_age_seconds']<=120)

def capture(store,bridges,primary):
    for symbol,b in bridges.items():
        try:
            s=b.snapshot()
            if not same_account(s,primary,symbol):continue
            positions=b.positions()
            trades=read_history(b,symbol)
            if not same_account(b.snapshot(),primary,symbol):continue
            store.record_pair(s,positions,trades)
        except (ValueError,OSError,TypeError,KeyError,OverflowError) as ex:
            # No synthetic zero sample for unavailable feed.
            continue

def view(store,primary,symbol,days):
    if not primary:return {'samples':[],'trades':[],'realized':[],'performance':None}
    return store.pair_view(primary['account'],primary['server'],symbol,days)

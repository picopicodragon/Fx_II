"""MT4 FILE_COMMON protocol. Input files from MT4 are untrusted."""
from __future__ import annotations
import csv
import io
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from .config import shared

CHART_FRAMES = ('M5','M15','H1','H4','D1','W1','MN1')

STATE_FIELDS = ('epoch','account','demo','server','symbol','digits','point','bid','ask',
                'tick_value','tick_size','lot_step','min_lot','max_lot','stop_level',
                'swap_long','swap_short','swap_type','balance','equity','free_margin','trade_allowed','quote_epoch','magic','currency','contract_size','tick_price_size','margin_currency')
FLOATS = {'point','bid','ask','tick_value','tick_size','lot_step','min_lot','max_lot','stop_level','swap_long','swap_short','balance','equity','free_margin','contract_size','tick_price_size'}
INTS = {'epoch','account','demo','digits','swap_type','trade_allowed','quote_epoch','magic'}


def rows(p: Path):
    for delay in (.03,.06,.12,.24,None):
        try:
            data = p.read_text(encoding='utf-8-sig')
            break
        except PermissionError as exc:
            if delay is None or getattr(exc,'winerror',None) not in (None,32,33):raise
            time.sleep(delay)
    if len(data) > 2_000_000: raise ValueError('File too large')
    return list(csv.reader(io.StringIO(data), delimiter='|'))


class Bridge:
    def __init__(self, directory=None):
        self.path = Path(directory or shared())

    def snapshot(self):
        path = self.path / 'state.csv'
        if not path.exists(): return None
        rr = rows(path)
        if len(rr) != 1 or len(rr[0]) != len(STATE_FIELDS): raise ValueError('EA 1.024 required: incomplete contract metadata')
        state = dict(zip(STATE_FIELDS, rr[0]))
        for k in FLOATS: state[k] = float(state[k])
        for k in INTS: state[k] = int(state[k])
        if not all(math.isfinite(state[k]) for k in FLOATS): raise ValueError('Nonfinite quote')
        if state['symbol'] != 'USDJPY' or not state['demo'] or state['account'] <= 0 or state['magic'] != 260112 or state['bid'] <= 0 or state['ask'] <= state['bid'] or state['point'] <= 0:
            raise ValueError('Wrong demo account/symbol/magic or quote')
        state['age_seconds'] = max(0, time.time() - path.stat().st_mtime)
        state['quote_age_seconds'] = max(0, state['quote_epoch']) + state['age_seconds']
        state['spread_pips'] = (state['ask'] - state['bid']) / (0.01 if state['digits'] in (2, 3) else 0.0001)
        return state

    def clock_offset(self,account):
        from .presentation import broker_offset
        p=self.path/'clock.csv'
        if not p.exists() or time.time()-p.stat().st_mtime>35:return None
        try:
            r=rows(p)
            if len(r)!=1 or len(r[0])!=3:return None
            acc,server,utc=map(int,r[0])
            if acc!=account or abs(time.time()-utc)>45:return None
            return broker_offset(server,utc)
        except (ValueError,OSError):return None

    def positions(self):
        path = self.path / 'positions.csv'
        if not path.exists() or time.time()-path.stat().st_mtime>40: raise ValueError('Position feed missing or stale')
        out = []
        for row in rows(path):
            if not row: continue
            if len(row) != 11: raise ValueError('Incomplete position export')
            ticket,side,lots,price,sl,tp,swap,pnl,opened,magic,symbol=row
            out.append(dict(ticket=int(ticket), side=side, lots=float(lots), price=float(price),sl=float(sl),tp=float(tp),swap=float(swap),pnl=float(pnl), opened=int(opened),magic=int(magic),symbol=symbol))
        return [p for p in out if p['magic']==260112 and p['symbol']=='USDJPY']

    def history(self):
        p=self.path / 'history.csv'
        if not p.exists() or time.time()-p.stat().st_mtime>180:return []
        out=[]
        for row in rows(p):
            if not row:continue
            if len(row)!=12:raise ValueError('Incomplete MT4 history export')
            ticket,side,lots,opened_at,closed_at,pnl,swap,commission,open_time,close_time,magic,symbol=row
            if int(magic)!=260112 or symbol!='USDJPY' or side not in ('BUY','SELL'):continue
            out.append(dict(ticket=int(ticket),side=side,lots=float(lots),open_price=float(opened_at),
                            close_price=float(closed_at),pnl=float(pnl),swap=float(swap),commission=float(commission),
                            open_time=int(open_time),close_time=int(close_time)))
        return out

    def adjustments(self,account):
        p=self.path/'balance_adjustments.csv'
        if not p.exists() or time.time()-p.stat().st_mtime>180:return []
        out=[]
        for r in rows(p):
            if not r:continue
            if len(r)!=6:raise ValueError('Incomplete balance adjustment')
            acc,ticket,at,amount,kind,comment=r
            amount=float(amount)
            if int(acc)!=account or not math.isfinite(amount) or int(kind) not in (6,7):continue
            out.append(dict(ticket=int(ticket),at=int(at),amount=amount,kind=int(kind),comment=comment[:300]))
        return out

    def bars(self, timeframe):
        if timeframe not in (*CHART_FRAMES,'M1',*('research_'+x for x in ('M1','M5','M15','H1','H4','D1'))): raise ValueError('bad timeframe')
        path = self.path / f'bars_{timeframe}.csv'
        if not path.exists(): return []
        out=[]
        for row in rows(path):
            if not row:continue
            if len(row)!=6:raise ValueError('Incomplete candle data')
            t,o,h,l,c,v=map(float,row)
            if not all(map(math.isfinite,(t,o,h,l,c,v))) or o<=0 or l<=0 or h < max(o,c,l) or l > min(o,c,h):raise ValueError('Invalid candle')
            out.append(dict(t=int(t),o=o,h=h,l=l,c=c,v=v))
        unique={x['t']:x for x in out}
        return sorted(unique.values(),key=lambda x:x['t'])

    def token(self):
        return (self.path / 'token.txt').read_text(encoding='ascii').strip()

    def write_command(self, command_id:int, kind:str, payload:dict):
        if kind not in ('BUY','SELL','CLOSE','MODIFY'):raise ValueError('invalid command')
        account=int(payload['account']); lots=float(payload.get('lots',0)); ticket=int(payload.get('ticket',0))
        sl=float(payload.get('sl',0)); tp=float(payload.get('tp',0)); risk=float(payload.get('risk_pct',0))
        if not all(math.isfinite(x) for x in (lots,sl,tp,risk)):raise ValueError('invalid numbers')
        expires=int(time.time()+45)
        line='|'.join([str(command_id),self.token(),str(account),'USDJPY',kind,
                       f'{lots:.2f}',f'{sl:.5f}',f'{tp:.5f}',str(ticket),f'{risk:.4f}',str(expires),'260112'])+'\n'
        self.path.mkdir(parents=True,exist_ok=True)
        tmp=self.path/'command.tmp'
        with tmp.open('w',encoding='ascii',newline='') as fh:
            fh.write(line);fh.flush();os.fsync(fh.fileno())
        os.replace(tmp,self.path/'command.csv')

    def ack(self):
        p=self.path/'ack.csv'
        if not p.exists():return None
        r=rows(p)
        if len(r)!=1 or len(r[0])!=4:return None
        try:return dict(id=int(r[0][0]),ok=r[0][1]=='OK',code=r[0][2],ticket=int(r[0][3]))
        except (ValueError,IndexError):return None

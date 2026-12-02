"""Opt-in paper scheduler. No MT4 writes, no additional AI requests."""
import json,time
from datetime import datetime
from zoneinfo import ZoneInfo
from .execution_plan import Limits,plan
from .execution_journal import prepare
from .paper_broker import fill,mark,report
from .broker_evidence import contract_from,MarkQuote
JST=ZoneInfo('Asia/Tokyo')
KEY='paper_enabled_v1'

def tick(engine,primary,pairs,state,settings,mode):
    store=engine.store
    pairs={s:p for s,p in pairs.items() if s!='AUDUSD'}
    if not primary or primary.get('demo')!=1:return
    account,server=primary['account'],primary['server']
    current=report(store,account,server)
    bridges=engine.bridges()
    # Continue protecting paper positions even when new entries disabled.
    for p in current['positions']:
        if p['closed'] is not None or p['symbol'] not in bridges:continue
        try:
            b=bridges[p['symbol']];q=b.snapshot()
            if (q['account'],q['server'])!=(account,server):continue
            c=MarkQuote(q,primary)
            if mode in ('open','closing','reopen'):mark(store,c,account=account,server=server,demo=True)
        except (ValueError,OSError,KeyError,TypeError):continue
    if (state.get('account'),state.get('server'))!=(account,server):return
    if store.get(KEY)!='true' or mode!='open' or not all(p['ready'] and not p['positions'] for p in pairs.values()):return
    with store.connect() as db:
        if db.execute('SELECT 1 FROM paper_positions WHERE account=? AND server=? AND closed IS NULL',(account,server)).fetchone():return
        if db.execute('SELECT 1 FROM execution_intents WHERE account=? AND server=? AND status=? AND expires>?',(account,server,'prepared',time.time())).fetchone():return
        last=db.execute('SELECT MAX(opened) FROM paper_positions WHERE account=? AND server=?',(account,server)).fetchone()[0]
        net=db.execute('SELECT COALESCE(SUM(pnl_jpy),0) FROM paper_positions WHERE account=? AND server=? AND closed IS NOT NULL',(account,server)).fetchone()[0]
    now=time.time();capital=settings.virtual_capital_jpy;equity=capital+net
    key='paper_limits_v1:'+str(account)+':'+server
    x=json.loads(store.get(key,'{}'));day=datetime.fromtimestamp(now,JST).date().isoformat()
    if x and x.get('capital')!=capital:
        store.set('paper_block_v1','仮想売買元本変更を検知。既存台帳の元本を維持してください。');return
    if not x:x=dict(capital=capital,day=day,daily_start=equity,high_water=equity)
    if x['day']!=day:x.update(day=day,daily_start=equity)
    x['high_water']=max(x['high_water'],equity)
    store.set(key,json.dumps(x))
    store.set('paper_block_v1','')
    for symbol,p in pairs.items():
        tech=state.get('pairs',{}).get(symbol,{}).get('technical') or {}
        fund=state.get('pairs',{}).get(symbol,{}).get('fundamental') or {}
        # Explicit conservative gate: no semantic consistency verifier yet.
        # The paper simulation uses directional agreement only; not eligible for broker execution.
        side=tech.get('signal')
        if side not in ('BUY','SELL') or side!=fund.get('signal') or min(tech.get('confidence',0),fund.get('confidence',0))<max(.72,settings.min_confidence):continue
        if (p.get('swap_diagnostic',{}).get('zero_unverified') or p.get('swap_diagnostic',{}).get('audit_blocked')):continue
        try:
            b=bridges[symbol];q=b.snapshot()
            if (q['account'],q['server'])!=(account,server):continue
            c=contract_from(b,q,primary)
            d=store.latest_decision('technical' if symbol=='USDJPY' else 'technical:'+symbol)
            if not d or d['signal']!=side or abs(d['at']-tech['at'])>30:continue
            meta=json.loads(d['metadata'])
            if meta.get('account')!=account or meta.get('symbol')!=symbol or meta.get('suggested_leverage')!=tech.get('suggested_leverage'):continue
            with store.connect() as db:
                if db.execute('SELECT 1 FROM execution_intents WHERE account=? AND server=? AND symbol=? AND decision_id=?',(account,server,symbol,d['id'])).fetchone():continue
            l=Limits(equity,primary['free_margin'],equity,x['daily_start'],x['high_water'],minutes_since_trade=(now-last)/60 if last else settings.min_minutes_between_trades,min_minutes_between_trades=settings.min_minutes_between_trades,leverage_cap=settings.portfolio_leverage_cap,risk_cap=settings.risk_per_trade_pct/100)
            result=plan(c,l,side,p['frames']['H1']['atr'],tech.get('suggested_leverage'),min(tech['confidence'],fund['confidence']),fund['signal'],now-tech['at'],now-fund['at'],mode,demo=True,margin_verified=True,consistent=True,spread_cap_pips=settings.max_spread_pips)
            i=prepare(store,account,server,d['id'],result,demo=True)
            fresh=b.snapshot()
            if not fresh or (fresh['account'],fresh['server'])!=(account,server):continue
            if fill(store,i,contract_from(b,fresh,primary),account=account,server=server,demo=True):return
        except (ValueError,OSError,KeyError,TypeError,OverflowError):continue

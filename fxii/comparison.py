"""Four isolated paper books; never publishes a broker command."""
import math,time,json
from datetime import datetime
from zoneinfo import ZoneInfo
from .execution_plan import Limits,plan
from .config import load_settings
JST=ZoneInfo('Asia/Tokyo')
BOOKS={f'{group}-{capital//1000}':(capital,('USDJPY','MXNJPY',last)) for group,last in [('A','AUDJPY'),('B','AUDUSD')] for capital in (150000,100000)}
def snapshot(db,account,server,book,quotes):
    key=(account,server,book)
    rows=[dict(r) for r in db.execute('SELECT * FROM comparison_positions WHERE account=? AND server=? AND book=? AND closed IS NULL',key)]
    realized=db.execute('SELECT COALESCE(SUM(pnl),0) FROM comparison_positions WHERE account=? AND server=? AND book=? AND closed IS NOT NULL',key).fetchone()[0]
    floating=0.;gross=0.;risk=0.;margin=0.;currency={}
    for r in rows:
        q=quotes[r['symbol']];q.validate()
        if not math.isclose(q.size,r['size'],rel_tol=1e-9):raise ValueError('Contract changed')
        sign=1 if r['side']=='BUY' else -1
        price=q.bid if sign==1 else q.ask
        unit=r['lots']*r['size']*q.quote_to_jpy
        n=price*unit
        floating+=sign*(price-r['entry'])*unit
        risk+=max(0,sign*(price-r['sl']))*unit
        gross+=n
        margin+=max(r['margin'],r['lots']*getattr(q,'margin_per_lot_jpy',r['margin']/r['lots']))
        for cur in (r['symbol'][:3],r['symbol'][3:]):currency[cur]=currency.get(cur,0)+n
    return dict(rows=rows,realized=realized,floating=floating,gross=gross,risk=risk,margin=margin,currency=currency)

def cycle(store,account,server,quotes,candidates,settings,mode,*,enabled,demo,now=None,entry_quotes=None):
    if demo is not True:raise ValueError('Demo identity required')
    now=time.time() if now is None else now
    day=datetime.fromtimestamp(now,JST).date().isoformat()
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for book,(capital,symbols) in BOOKS.items():
            key=(account,server,book)
            row=db.execute('SELECT * FROM comparison_books WHERE account=? AND server=? AND book=?',key).fetchone()
            if not row and not enabled:continue
            if not row:
                db.execute('INSERT INTO comparison_books VALUES(?,?,?,?,?,?,?,?)',(*key,capital,now,day,capital,capital))
                row=db.execute('SELECT * FROM comparison_books WHERE account=? AND server=? AND book=?',key).fetchone()
            if mode in ('open','closing','reopen'):
                for r in db.execute('SELECT * FROM comparison_positions WHERE account=? AND server=? AND book=? AND closed IS NULL',key).fetchall():
                    try:
                        q=quotes[r['symbol']];q.validate()
                        if not math.isclose(q.size,r['size'],rel_tol=1e-9):continue
                        sign=1 if r['side']=='BUY' else -1
                        price=q.bid if sign==1 else q.ask
                        stop=sign*(price-r['sl'])<=0;take=sign*(price-r['tp'])>=0
                        if stop or take:
                            pnl=sign*(price-r['entry'])*r['lots']*r['size']*q.quote_to_jpy
                            db.execute('UPDATE comparison_positions SET closed=?,exit=?,pnl=?,reason=? WHERE id=?',(now,price,pnl,'SL' if stop else 'TP',r['id']))
                    except (ValueError,KeyError,TypeError):continue
            try:s=snapshot(db,*key,quotes)
            except (ValueError,KeyError,TypeError):continue
            equity=capital+s['realized']+s['floating']
            daily=row['daily_start'] if row['day']==day else equity
            high=max(row['high_water'],equity)
            db.execute('UPDATE comparison_books SET day=?,daily_start=?,high_water=? WHERE account=? AND server=? AND book=?',(day,daily,high,*key))
            if not enabled or mode!='open' or not all(sym in (entry_quotes if entry_quotes is not None else quotes) for sym in symbols):continue
            if equity<=daily*(1-min(3,settings.daily_loss_limit_pct)/100) or equity<=high*(1-min(8,settings.max_drawdown_pct)/100):continue
            for sym in symbols:
                d=candidates.get(sym)
                if not d:continue
                try:
                    q=(entry_quotes if entry_quotes is not None else quotes)[sym];q.validate()
                    s=snapshot(db,*key,quotes)
                    equity=capital+s['realized']+s['floating']
                    if equity<=daily*(1-min(3,settings.daily_loss_limit_pct)/100) or equity<=high*(1-min(8,settings.max_drawdown_pct)/100):continue
                    if db.execute('SELECT 1 FROM comparison_positions WHERE account=? AND server=? AND book=? AND symbol=? AND decision_id=?',(*key,sym,d['id'])).fetchone():continue
                    last=db.execute('SELECT MAX(opened) FROM comparison_positions WHERE account=? AND server=? AND book=? AND symbol=?',(*key,sym)).fetchone()[0]
                    l=Limits(equity,equity-s['margin'],equity-s['margin'],daily,high,gross=s['gross'],stop_risk=s['risk'],positions=len(s['rows']),symbol_positions=sum(r['symbol']==sym for r in s['rows']),minutes_since_trade=(now-last)/60 if last else settings.min_minutes_between_trades,min_minutes_between_trades=settings.min_minutes_between_trades,leverage_cap=min(settings.portfolio_leverage_cap,d.get('dynamic_cap',2)),risk_cap=settings.risk_per_trade_pct/100,currency_gross=max(s['currency'].get(sym[:3],0),s['currency'].get(sym[3:],0)))
                    if l.minutes_since_trade<settings.min_minutes_between_trades:continue
                    p=plan(q,l,d['side'],d['atr'],d['advisory'],d['confidence'],d['fund_side'],now-d['at'],now-d['fund_at'],mode,demo=True,margin_verified=True,consistent=d['consistent'],spread_cap_pips=settings.max_spread_pips)
                    entry=q.ask if d['side']=='BUY' else q.bid
                    db.execute('INSERT INTO comparison_positions(account,server,book,symbol,decision_id,side,lots,size,entry,sl,tp,margin,opened) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,sym,d['id'],d['side'],p['lots'],q.size,entry,p['sl'],p['tp'],p['margin_jpy'],now))
                except (ValueError,TypeError,KeyError,OverflowError):continue

def report(store,account,server,quotes=None):
    out=[]
    with store.connect() as db:
        for book,(capital,symbols) in BOOKS.items():
            key=(account,server,book)
            b=db.execute('SELECT * FROM comparison_books WHERE account=? AND server=? AND book=?',key).fetchone()
            n,pnl=db.execute('SELECT COUNT(*),COALESCE(SUM(pnl),0) FROM comparison_positions WHERE account=? AND server=? AND book=? AND closed IS NOT NULL',key).fetchone()
            opened=[dict(r) for r in db.execute('SELECT * FROM comparison_positions WHERE account=? AND server=? AND book=? AND closed IS NULL',key)]
            data=dict(book=book,capital=capital,symbols=symbols,started=b['started'] if b else None,closed_count=n,realized_price_pnl_jpy=pnl,positions=opened,swap_verified=False,commission_verified=False,net_profit_jpy=None)
            try:
                s=snapshot(db,*key,quotes or {})
                data.update(floating_jpy=s['floating'],equity_price_only=capital+pnl+s['floating'],gross_jpy=s['gross'],margin_jpy=s['margin'],stop_risk_jpy=s['risk'],currency_gross_jpy=s['currency'])
            except (ValueError,KeyError,TypeError):data.update(floating_jpy=None,equity_price_only=None)
            if b:
                api=db.execute('SELECT COALESCE(SUM(COALESCE(actual_jpy,reserve_jpy)),0) FROM ledger WHERE at>=?',(b['started'],)).fetchone()[0]
                data['shared_api_cost_jpy']=api
                settings=load_settings()
                infra=settings.infrastructure_monthly_jpy*max(0,time.time()-b['started'])/(30*86400)
                data['estimated_infrastructure_jpy']=infra
                data['price_pnl_less_full_shared_cost_jpy']=pnl-api-infra
                data['cost_basis']='Each alternative book bears full shared cost independently; excludes unverified swap and commission'
            data['return_pct_price_only']=100*(data['equity_price_only']/capital-1) if data['equity_price_only'] is not None else None
            data['drawdown_pct_price_only']=100*max(0,1-data['equity_price_only']/b['high_water']) if b and b['high_water']>0 and data['equity_price_only'] is not None else None
            out.append(data)
    return dict(mode='comparison_paper_only',execution_enabled=False,books=out)

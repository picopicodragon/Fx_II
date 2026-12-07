"""Read-only history of independent virtual books, never broker or exit-trial P/L."""
import math,time
from collections import defaultdict
from datetime import datetime
from .manual_swap import identity
from .official_swap import JST
from .strategy_research import STRATEGIES as LEGACY
from .disagreement_research import STRATEGIES as SHADOW

STRATEGIES=LEGACY+SHADOW
DAYS=(1,7,30,90,0)
POLICY='strategy_history_v1'

def finite(v):
    return type(v) in (int,float) and math.isfinite(v)

def curve(book,trades,start,now):
    capital=book['capital'];started=book['started']
    if not finite(capital) or capital<=0 or not finite(started) or started>now:
        raise ValueError('Invalid book baseline')
    left=max(start,started)
    pnl=swap=0.;closed=wins=0;peak=capital;max_dd=0.;points=[]
    def point(at):
        equity=capital+pnl
        return dict(at=at,price_pnl=pnl,hypothetical_swap=swap,hypothetical_net=pnl+swap,
                    realized_equity=equity,return_pct=100*pnl/capital,closed=closed,
                    win_rate=100*wins/closed if closed else None,drawdown_pct=100*max(0,1-equity/peak))
    for r in trades:
        if not finite(r['opened']) or r['opened']<started or r['opened']>now:
            raise ValueError('Invalid entry time')
        if r['closed'] is not None and (not finite(r['closed']) or r['closed']<r['opened']):
            raise ValueError('Invalid close time')
    settled=sorted((r for r in trades if r['closed'] is not None and r['closed']<=now),key=lambda r:(r['closed'],r['id']))
    # Baseline includes all earlier decisions; do not reset at the display window.
    for r in settled:
        if not finite(r['pnl']) or not finite(r['hypothetical_swap']):
            raise ValueError('Incomplete realized P/L')
        if r['closed']>=left and not points:points.append(point(left))
        pnl+=r['pnl'];swap+=r['hypothetical_swap'];closed+=1;wins+=r['pnl']>0
        peak=max(peak,capital+pnl);max_dd=max(max_dd,point(r['closed'])['drawdown_pct'])
        if r['closed']>=left:points.append(point(r['closed']))
    if not points:points.append(point(left))
    if points[-1]['at']<now:points.append(point(now))
    return dict(status='ok',points=points,summary=dict(point(now),capital=capital,started=started,
                open=sum(r['closed'] is None or r['closed']>now for r in trades),realized_max_dd=max_dd,
                observed_max_dd=book['max_dd'] if finite(book['max_dd']) else None))

def report(store,primary,days=7,now=None):
    if days not in DAYS:raise ValueError('Unsupported history range')
    now=time.time() if now is None else now
    out=dict(policy=POLICY,execution_enabled=False,account_ready=False,status='account_unavailable',
             as_of=now,days=days,books=[],recent_trades=[],recent_trade_count=0)
    try:key=(identity(primary),primary['server'])
    except (ValueError,KeyError,TypeError):return out
    out.update(account_ready=True,status='ok')
    with store.connect() as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        books={r['strategy']:dict(r) for r in db.execute('SELECT * FROM strategy_books WHERE account=? AND server=?',key) if r['strategy'] in STRATEGIES}
        earliest=min((b['started'] for b in books.values() if finite(b['started']) and b['started']<=now),default=now)
        start=max(earliest,now-days*86400) if days else earliest
        out['from']=start
        trades=defaultdict(list)
        for r in db.execute("""SELECT id,strategy,symbol,side,lots,opened,closed,entry,exit,pnl,hypothetical_swap,reason,
                              COALESCE(json_extract(detail,'$.policy'),'legacy') AS entry_policy,
                              COALESCE(json_extract(detail,'$.exit_policy'),'fixed_tp_legacy') AS exit_policy
                              FROM strategy_trades WHERE account=? AND server=? AND opened<=? ORDER BY opened,id""",(*key,now)):
            if r['strategy'] in books:trades[r['strategy']].append(dict(r))
        # One saved evaluation per hour. Missing hours are not synthesized.
        daily=defaultdict(lambda:defaultdict(lambda:dict(observed_hours=0,eligible_hours=0,partial_hours=0)))
        for group,strategies in (('candidates',LEGACY),('shadow_candidates',SHADOW)):
            for r in db.execute("""SELECT e.hour,e.at,json_extract(j.value,'$.strategy') AS strategy,
                COUNT(*) AS candidates,MAX(CASE WHEN json_extract(j.value,'$.eligible')=1 THEN 1 ELSE 0 END) AS eligible
                FROM strategy_evaluations e,json_each(e.data,?) j
                WHERE e.account=? AND e.server=? AND e.at>=? AND e.at<=?
                GROUP BY e.hour,e.at,strategy ORDER BY e.at""",('$.'+group,*key,start,now)):
                s=r['strategy']
                if s not in strategies or s not in books or r['at']<books[s]['started']:continue
                date=datetime.fromtimestamp(r['at'],JST).date().isoformat()
                d=daily[s][date]
                d['observed_hours']+=1;d['eligible_hours']+=int(r['eligible'])
                d['partial_hours']+=int(r['candidates']!=8)
                d['last_at']=r['at']
        recent=[]
        for s in STRATEGIES:
            b=books.get(s)
            item=dict(strategy=s,status='not_started',points=[],summary=None,activity=[])
            if b:
                try:item.update(curve(b,trades[s],start,now))
                except (ValueError,TypeError,ArithmeticError):item['status']='invalid_history'
                item['activity']=[dict(date=date,**d) for date,d in sorted(daily[s].items())]
                for r in trades[s]:
                    if r['opened']>=start or r['closed'] is None or r['closed']>=start:
                        # No future close details at an explicit historical cutoff.
                        if r['closed'] is not None and r['closed']>now:
                            r=dict(r,closed=None,exit=None,pnl=None,hypothetical_swap=None,reason=None)
                        recent.append(r)
            out['books'].append(item)
        recent.sort(key=lambda r:(r['closed'] if r['closed'] is not None else r['opened'],r['id']),reverse=True)
        out['recent_trade_count']=len(recent);out['recent_trades']=recent[:100]
    return out

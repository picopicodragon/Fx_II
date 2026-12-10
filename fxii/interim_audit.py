"""Read-only interim audit; no orders or eligibility overrides."""
import json,sqlite3,math,time
from collections import defaultdict,Counter
from contextlib import closing
from pathlib import Path

def replay_exits(src,key,now):
    """Matched fixed SL and time variants; only complete observed quotes, price bp."""
    if not src.execute("SELECT 1 FROM sqlite_master WHERE name='ai_quality_quotes'").fetchone():return []
    groups=defaultdict(list)
    variants=((1.,1.),(.75,1.),(1.25,1.),(1.,.5),(1.,1.5))
    for r in src.execute("SELECT * FROM strategy_trades WHERE account=? AND server=? AND closed IS NOT NULL AND opened>=? ORDER BY opened DESC LIMIT 200",(*key,now-90*86400)):
        r=dict(r)
        if r['side'] not in ('BUY','SELL'):continue
        start,end=r['opened'],r['deadline'];entry=r['entry'];sign=1 if r['side']=='BUY' else -1
        if not all(math.isfinite(x) for x in (start,end,entry,r['sl'],r['tp'])) or not 0<end-start<=7*86400 or entry<=0:continue
        final=start+1.5*(end-start)
        if final+120>now:continue
        qs=src.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at BETWEEN ? AND ? ORDER BY at',(*key,r['symbol'],start,final+120)).fetchall()
        last=start;values={}
        for q in qs:
            if q['at']-last>180 or not 0<q['bid']<=q['ask']:break
            last=q['at'];price=q['bid'] if sign>0 else q['ask']
            for slmult,tmult in variants:
                name=(slmult,tmult)
                if name in values:continue
                stop=entry+(r['sl']-entry)*slmult
                if sign*(price-stop)<=0 or sign*(price-r['tp'])>=0 or q['at']>=start+tmult*(end-start):
                    values[name]=sign*(price-entry)/entry*10000
            if len(values)==len(variants):break
        if len(values)==len(variants):
            for v,x in values.items():groups[(r['symbol'],*v)].append((x,values[(1.,1.)]))
    return [dict(symbol=s,sl_multiplier=a,time_multiplier=b,n=len(v),mean_bp=sum(x for x,y in v)/len(v),delta_bp=sum(x-y for x,y in v)/len(v),scope='fixed SL/TP, complete matched quotes, price only') for (s,a,b),v in sorted(groups.items())]

def report(src,key,root):
    groups=defaultdict(list)
    columns={r[1] for r in src.execute("PRAGMA table_info(strategy_trades)")}
    if not {"symbol","reason","opened"}<=columns:return dict(execution_enabled=False,scope="insufficient schema")
    for r in src.execute("SELECT * FROM strategy_trades WHERE account=? AND server=? AND closed IS NOT NULL AND pnl IS NOT NULL",key):
        r=dict(r);groups[(r['symbol'],r['reason'] or 'unknown')].append(r)
    exits=[]
    for (symbol,reason),rows in sorted(groups.items()):
        exits.append(dict(symbol=symbol,reason=reason,n=len(rows),price_pnl=sum(x['pnl'] for x in rows),mean_hours=sum((x['closed']-x['opened'])/3600 for x in rows)/len(rows),wins=sum(x['pnl']>0 for x in rows)))
    variants=[]
    if src.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='strategy_exit_trials'").fetchone():
        variants=[dict(r) for r in src.execute("""SELECT t.symbol,v.variant,COUNT(*) n,SUM(v.pnl) price_pnl,SUM(t.pnl) baseline_pnl
        FROM strategy_exit_trials v JOIN strategy_trades t ON t.id=v.trade_id
        WHERE t.account=? AND t.server=? AND v.closed IS NOT NULL AND t.closed IS NOT NULL AND v.pnl IS NOT NULL AND t.pnl IS NOT NULL
        GROUP BY t.symbol,v.variant""",key)]
    # Paired historical comparisons only; no automatic parameter selection.
    providers=[]
    try:
        with closing(sqlite3.connect((Path(root)/'participation.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
            db.row_factory=sqlite3.Row
            providers=[dict(r) for r in db.execute('SELECT * FROM provider_status ORDER BY provider')]
    except sqlite3.Error:pass
    row=src.execute('SELECT at,data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
    cycle=json.loads(row['data']) if row else {}
    reasons=Counter(str(x.get('reason','unknown')) for x in cycle.get('candidates',[]) if not x.get('eligible'))
    blockers=Counter(str(b) for x in cycle.get('candidates',[]) for b in x.get('context_blockers',[]))
    columns={r[1] for r in src.execute('PRAGMA table_info(strategy_trades)')}
    replay=replay_exits(src,key,time.time()) if {'deadline','sl','tp','entry','opened','side'}<=columns else []
    gaps=[]
    for symbol in ('USDJPY','MXNJPY','AUDJPY','AUDUSD') if src.execute("SELECT 1 FROM sqlite_master WHERE name='pair_samples'").fetchone() else ():
        stamps=[r[0] for r in src.execute('SELECT at FROM pair_samples WHERE account=? AND server=? AND symbol=? ORDER BY at',(*key,symbol))]
        intervals=[b-a for a,b in zip(stamps,stamps[1:])]
        gaps.append(dict(symbol=symbol,observations=len(stamps),gaps_over_180s=sum(x>180 for x in intervals),longest_seconds=max(intervals,default=None),scope='includes market closures; not a network-outage count'))
    delays=[dict(r) for r in src.execute("SELECT symbol,COUNT(*) n,AVG(closed-deadline) mean_seconds,MAX(closed-deadline) max_seconds FROM strategy_trades WHERE account=? AND server=? AND closed>deadline AND deadline>opened GROUP BY symbol",key)] if 'deadline' in columns else []
    return dict(observation_gaps=gaps,exit_delays=delays,execution_enabled=False,exit_replay=replay,exit_by_currency_reason=exits,paired_exit_variants=variants,provider_status=providers,
                cycle_at=row['at'] if row else None,excluded_reasons=dict(reasons),context_blockers=dict(blockers),
                scope='observed paper trades only; exploratory paired exits, no live optimization')

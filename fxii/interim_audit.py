"""Read-only interim audit; no orders or eligibility overrides."""
import json,sqlite3
from collections import defaultdict,Counter
from contextlib import closing
from pathlib import Path

def report(src,key,root):
    groups=defaultdict(list)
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
    return dict(execution_enabled=False,exit_by_currency_reason=exits,paired_exit_variants=variants,provider_status=providers,
                cycle_at=row['at'] if row else None,excluded_reasons=dict(reasons),context_blockers=dict(blockers),
                scope='observed paper trades only; exploratory paired exits, no live optimization')

"""Prospective paired paper exits; no broker I/O or order permissions."""
import math

LEGACY_VARIANTS=('TP-00','TR-10','TR-20','TR-30','TR-40','TR-ATR')
FLOOR_VARIANTS=('TR-10F','TR-20F','TR-30F','TR-40F','TR-ATRF')
VARIANTS=LEGACY_VARIANTS+FLOOR_VARIANTS
FLOOR_POLICY='target_floor_trailing_v1'
PRIMARY='TR-20'
POLICY='target_trailing_v1'
MODES=('open','closing','reopen')

def advance(side,entry,sl,target,price,variant,atr,armed=False,peak=0.):
    """Peak is favorable price distance from entry, using observed quotes only."""
    if side not in ('BUY','SELL') or variant not in VARIANTS:raise ValueError('Invalid exit policy')
    if not all(math.isfinite(v) and v>0 for v in (entry,sl,target,price,atr)) or not math.isfinite(peak) or peak<0:
        raise ValueError('Invalid exit inputs')
    sign=1 if side=='BUY' else -1
    if sign*(target-entry)<=0 or sign*(entry-sl)<=0:raise ValueError('Invalid target or SL')
    gain=sign*(price-entry)
    peak=max(peak,gain,0.)
    eps=1e-12*max(1.,abs(entry))
    if variant=='TP-00':
        return False,peak,None,'SL' if sign*(price-sl)<=eps else 'TP' if sign*(price-target)>=-eps else None
    was_armed=bool(armed)
    armed=bool(armed or sign*(price-target)>=-eps)
    floor=variant in FLOOR_VARIANTS
    base=variant[:-1] if floor else variant
    line=None
    if armed:
        kept=max(0.,peak-atr) if base=='TR-ATR' else peak*(1-int(base[3:])/100)
        if floor:kept=max(sign*(target-entry),kept)
        line=entry+sign*kept
    # On first target observation allow continuation, even at the exact target.
    # Subsequent executable quote at/beyond the line triggers an observed-price
    # exit; never fabricate a fill at the floor after a price gap.
    reason='SL' if sign*(price-sl)<=eps else 'TRAIL' if armed and (not floor or was_armed) and sign*(price-line)<=eps else None
    return armed,peak,line,reason

def register(db,trade_id,atr):
    if not math.isfinite(atr) or atr<=0:raise ValueError('Invalid entry ATR')
    for variant in VARIANTS:
        db.execute('INSERT INTO strategy_exit_trials(trade_id,variant,atr) VALUES(?,?,?)',(trade_id,variant,atr))

def mark(db,key,marks,mode,now):
    if mode not in MODES:return
    rows=db.execute("""SELECT t.*,v.variant,v.atr,v.armed,v.peak
        FROM strategy_exit_trials v JOIN strategy_trades t ON t.id=v.trade_id
        WHERE t.account=? AND t.server=? AND v.closed IS NULL""",key).fetchall()
    for r in rows:
        q=marks.get(r['symbol'])
        try:
            if q is None:continue
            q.validate()
            if not math.isclose(q.size,r['size'],rel_tol=1e-9):continue
            sign=1 if r['side']=='BUY' else -1
            price=q.bid if sign>0 else q.ask
            armed,peak,line,reason=advance(r['side'],r['entry'],r['sl'],r['tp'],price,r['variant'],r['atr'],r['armed'],r['peak'])
            if reason is None and now>=r['deadline']:reason='TIME'
            if r['strategy']=='E_ROLLOVER':
                from .rollover_strategy import exit_reason
                reason=exit_reason(r,q,now,reason)
            if reason:
                pnl=sign*(price-r['entry'])*q.size*r['lots']*q.quote_to_jpy
                swap=r['daily_swap']*max(0,int((now-r['opened'])//86400))
                if r['strategy']=='E_ROLLOVER':
                    from .rollover_strategy import hypothetical_credit
                    swap=hypothetical_credit(r,now,reason)
                if not all(math.isfinite(v) for v in (pnl,swap)):raise ValueError('Invalid trial P/L')
                db.execute('UPDATE strategy_exit_trials SET armed=?,peak=?,trail_price=?,closed=?,exit=?,pnl=?,hypothetical_swap=?,reason=? WHERE trade_id=? AND variant=?',
                           (int(armed),peak,line,now,price,pnl,swap,reason,r['id'],r['variant']))
            else:
                db.execute('UPDATE strategy_exit_trials SET armed=?,peak=?,trail_price=? WHERE trade_id=? AND variant=?',
                           (int(armed),peak,line,r['id'],r['variant']))
        except (ValueError,KeyError,TypeError,ArithmeticError):continue

def report(db,key,strategies=None):
    rows=[dict(r) for r in db.execute("""SELECT t.strategy,t.symbol,t.side,t.id AS cohort,t.opened,t.entry,t.tp AS target,t.sl,
            v.variant,v.armed,v.peak,v.trail_price,v.closed,v.exit,v.pnl,v.hypothetical_swap,v.reason
        FROM strategy_exit_trials v JOIN strategy_trades t ON t.id=v.trade_id
        WHERE t.account=? AND t.server=? ORDER BY t.id,v.variant""",key)]
    if strategies is not None:rows=[r for r in rows if r['strategy'] in strategies]
    cohorts={}
    for r in rows:cohorts.setdefault(r['cohort'],[]).append(r)
    # Keep historical six-way comparisons on their original cohort basis.
    # Expanded comparison only includes cohorts actually registered with all
    # eleven variants at entry. Never backfill missing historical variants.
    def completed(rs,variants):
        by={r['variant']:r for r in rs}
        return all(v in by and by[v]['closed'] is not None for v in variants)
    legacy={k for k,rs in cohorts.items() if completed(rs,LEGACY_VARIANTS)}
    expanded={k for k,rs in cohorts.items() if {r['variant'] for r in rs}==set(VARIANTS)}
    complete_expanded={k for k in expanded if completed(cohorts[k],VARIANTS)}
    fixed={r['cohort']:r for r in rows if r['variant']=='TP-00'}
    def floor_shortfall(r):
        if r['variant'] not in FLOOR_VARIANTS or not r['armed'] or r['closed'] is None:return False
        return (1 if r['side']=='BUY' else -1)*(r['exit']-r['target']) < -1e-12*max(1.,abs(r['entry']))
    groups=[]
    for strategy in sorted({r['strategy'] for r in rows}):
        for variant in VARIANTS:
            rs=[r for r in rows if r['strategy']==strategy and r['variant']==variant]
            matched=[r for r in rs if r['cohort'] in (complete_expanded if variant in FLOOR_VARIANTS else legacy)]
            paired=[r for r in rs if r['cohort'] in complete_expanded]
            shortfalls=[r for r in rs if floor_shortfall(r)]
            retention=[100*(1 if r['side']=='BUY' else -1)*(r['exit']-r['entry'])/r['peak'] for r in matched if r['peak']>0]
            groups.append(dict(strategy=strategy,variant=variant,entries=len(rs),closed=sum(r['closed'] is not None for r in rs),
                mean_peak_retention_pct=sum(retention)/len(retention) if retention else None,
                matched_closed=len(matched),matched_price_pnl=sum(r['pnl'] for r in matched),
                matched_hypothetical_swap=sum(r['hypothetical_swap'] for r in matched),
                matched_win_rate=100*sum(r['pnl']>0 for r in matched)/len(matched) if matched else None,
                matched_basis='expanded_11' if variant in FLOOR_VARIANTS else 'legacy_6',
                expanded_matched_closed=len(paired),expanded_price_pnl=sum(r['pnl'] for r in paired),
                expanded_hypothetical_swap=sum(r['hypothetical_swap'] for r in paired),
                expanded_delta_vs_fixed=sum(r['pnl']-fixed[r['cohort']]['pnl'] for r in paired) if paired else None,
                floor_armed_closed=sum(bool(r['armed']) and r['closed'] is not None for r in rs) if variant in FLOOR_VARIANTS else None,
                floor_shortfall_count=len(shortfalls) if variant in FLOOR_VARIANTS else None))
    return dict(policy=POLICY,primary=PRIMARY,variants=list(VARIANTS),execution_enabled=False,
        floor_policy=FLOOR_POLICY,floor_variants=list(FLOOR_VARIANTS),
        cohort_count=len(cohorts),complete_cohorts=len(legacy),expanded_cohort_count=len(expanded),
        expanded_complete_cohorts=len(complete_expanded),legacy_only_cohort_count=len(set(cohorts)-expanded),groups=groups,
        active=[r for r in rows if r['closed'] is None],basis='same entry and size; legacy six and expanded eleven matched separately; observed quote exits; floor is a trigger, not a guaranteed fill; no verified settlement or full costs')

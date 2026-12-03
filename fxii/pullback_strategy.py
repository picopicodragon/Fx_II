"""Prospective paper-only trend-resumption hypothesis. No order or AI calls."""
import math
from .monitor import metrics
from .candle_freshness import fresh

POLICY='trend_pullback_early_v1'
HOURS=24

def evidence(engine,primary,pairs,now):
    """Use only exported closed candles matching the current collected frames.
    Reject stale/future/gapped recent intraday bars; no reconstruction of missed entries.
    """
    out={}
    try:bridges=engine.bridges()
    except (AttributeError,ValueError,OSError):return out
    for symbol,b in bridges.items():
        try:
            p=pairs[symbol]
            if not p.get('ready'):continue
            # A quote-only adapter can support the other paper strategies without
            # providing the extra closed-bar provenance required by F_PULLBACK.
            if not all(callable(getattr(b,name,None)) for name in ('snapshot','clock_offset','bars')):continue
            q=b.snapshot();offset=b.clock_offset(primary['account'])
            if not q or (q['account'],q['server'],q['symbol'],q['demo'])!=(primary['account'],primary['server'],symbol,1):continue
            if offset not in (7200,10800) or not 0<=q['age_seconds']<=35 or not 0<=q['quote_age_seconds']<=120 or abs(q['epoch']-offset-now)>120:continue
            prior={}
            for tf,seconds in (('M15',900),('H1',3600),('H4',14400),('D1',86400)):
                bars=b.bars(tf);cur=p['frames'][tf]
                if len(bars)<66 or not fresh(b,q,bars,seconds) or bars[-1]['t']!=cur['t'] or bars[-1]['c']!=cur['close']:raise ValueError('Unmatched closed bar')
                if bars[-1]['t']+seconds-offset>now:raise ValueError('Future candle')
                if tf in ('M15','H1','H4') and (bars[-1]['t']-bars[-2]['t']!=seconds or now-(bars[-1]['t']+seconds-offset)>seconds+120):raise ValueError('Stale or gapped pullback bar')
                prior[tf]=metrics(bars[:-1])
            out[symbol]=prior
        except (AttributeError,ValueError,OSError,KeyError,TypeError,ArithmeticError):continue
    return out

def signal(side,frames,prior,model=None):
    if side not in ('BUY','SELL'):raise ValueError('Invalid pullback side')
    sign=1 if side=='BUY' else -1
    try:
        h,m,d,fast=(frames[k] for k in ('H1','H4','D1','M15'))
        ph,pm,pd,pf=(prior[k] for k in ('H1','H4','D1','M15'))
        a=h['atr'];r=h['rsi'] if sign>0 else 100-h['rsi'];old=ph['rsi'] if sign>0 else 100-ph['rsi']
        hist=sign*(fast['macd']-fast['macd_signal']);oldhist=sign*(pf['macd']-pf['macd_signal'])
        gap=sign*(h['bb_middle']-h['close'])
        edge=h['bb_lower'] if sign>0 else h['bb_upper']
        oldedge=ph['bb_lower'] if sign>0 else ph['bb_upper']
        distance=sign*(h['close']-edge)
        previous_distance=sign*(ph['close']-oldedge)
        nums=[a,r,old,hist,oldhist,gap,distance,previous_distance,m['adx'],h['atr_ratio'],m['atr_ratio'],fast['change_pct']]
        for cur,prev in ((m,pm),(d,pd)):nums.extend((cur['ema20'],cur['ema50'],prev['ema20']))
        if not all(math.isfinite(v) for v in nums) or a<=0 or not 0<=r<=100 or not 0<=old<=100:raise ValueError('Invalid pullback indicators')
        if max(h['atr_ratio'],m['atr_ratio'])>1.5:raise ValueError('Pullback high volatility')
        if m['adx']<20 or any(sign*(v['ema20']-v['ema50'])<=0 or sign*(v['ema20']-prev['ema20'])<=0 for v,prev in ((m,pm),(d,pd))):raise ValueError('Pullback higher trend not aligned')
        if not 30<=r<=45 or not old<r or min(distance,previous_distance)>.25*a or not -.5*a<=distance<=.5*a or gap<=0:raise ValueError('Pullback location or RSI recovery absent')
        # Momentum may still be adverse: seek improvement before a MACD crossover.
        if not oldhist<hist<0:raise ValueError('Pullback pre-crossover momentum recovery absent')
        if sign*fast['change_pct']<-.1:raise ValueError('Pullback rapid adverse move')
        move=min(1.5*a,gap)
        model_support=False
        if model and model.get('usable') is True:
            bp=model.get('predicted_bp')
            if type(bp) not in (int,float) or not math.isfinite(bp):raise ValueError('Invalid validated pullback forecast')
            if sign*bp<0:raise ValueError('Validated forecast opposes pullback')
            model_support=sign*bp>0
        return dict(policy=POLICY,move=sign*move,scenario_target=h['close']+sign*move,
            h1_rsi=h['rsi'],previous_h1_rsi=ph['rsi'],m15_histogram=sign*hist,
            previous_m15_histogram=sign*oldhist,upper_adx=m['adx'],distance_atr=distance/a,
            model_support=model_support,signal_bar=fast['t'],scenario_hours=HOURS)
    except (KeyError,TypeError,ArithmeticError) as ex:raise ValueError('Pullback closed-bar evidence unavailable') from ex

def timing_report(db,key,now):
    """Descriptive actual paper entry matches, not hindsight fills or causal estimates.
    Match first A entry on same side/pair after F within 24h. Include unmatched cases.
    """
    rows=db.execute("""SELECT f.*,a.id AS a_id,a.entry AS a_entry,a.opened AS a_opened
        FROM strategy_trades f LEFT JOIN strategy_trades a ON a.id=(
            SELECT x.id FROM strategy_trades x WHERE x.account=f.account AND x.server=f.server
            AND x.strategy='A_TREND' AND x.symbol=f.symbol AND x.side=f.side
            AND x.opened>=f.opened AND x.opened<=f.opened+86400 AND x.opened<=?
            AND json_extract(x.detail,'$.exit_policy')='target_trailing_v1'
            ORDER BY x.opened,x.id LIMIT 1)
        WHERE f.account=? AND f.server=? AND f.strategy='F_PULLBACK' AND f.opened<=?
        ORDER BY f.opened,f.id""",(now,*key,now)).fetchall()
    matches=[];pending=unmatched=0
    for f in rows:
        if f['a_id'] is None:
            if now-f['opened']<86400:pending+=1
            else:unmatched+=1
            continue
        pip=.01 if f['symbol'].endswith('JPY') else .0001
        sign=1 if f['side']=='BUY' else -1
        matches.append(dict(f_id=f['id'],a_id=f['a_id'],symbol=f['symbol'],side=f['side'],
            improvement_pips=sign*(f['a_entry']-f['entry'])/pip,lead_minutes=(f['a_opened']-f['opened'])/60,
            f_closed_before_a=f['closed'] is not None and f['closed']<=f['a_opened']))
    closed=[f for f in rows if f['closed'] is not None and f['closed']<=now]
    stops=sum(f['reason']=='SL' for f in closed)
    return dict(policy=POLICY,execution_enabled=False,entries=len(rows),matched=len(matches),pending=pending,unmatched_24h=unmatched,
        mean_entry_improvement_pips=sum(x['improvement_pips'] for x in matches)/len(matches) if matches else None,
        mean_lead_minutes=sum(x['lead_minutes'] for x in matches)/len(matches) if matches else None,
        closed=len(closed),stop_exits=stops,stop_exit_pct=100*stops/len(closed) if closed else None,
        loss_exits=sum(f['pnl']<0 for f in closed),closed_before_a=sum(x['f_closed_before_a'] for x in matches),
        recent_matches=matches[-20:],basis='observed paper fills only; first A within 24h; unmatched retained; overlapping matches possible; SL rate is not forecast error rate')

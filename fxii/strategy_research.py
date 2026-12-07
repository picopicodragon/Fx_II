"""Independent experimental strategies: never import order transport or publish a command.

All numerical thresholds are research hypotheses, not validated trading signals.
"""
import json,math,time,statistics
from datetime import datetime
from dataclasses import replace
from .official_swap import JST
from .manual_swap import identity,current,DAILY_BASES,cash
from .execution_plan import Limits,research_plan,TRIAL_CONFIDENCE,TRIAL_RISK
from .demo_rank import scenario,SWAP_WEIGHT
from .research_quotes import feeds,PAPER_MARGIN_RATE
from . import profit_trailing as exits
from . import pullback_strategy as pullback
from . import disagreement_research as shadow
from . import participation

STRATEGIES=('A_TREND','B_LEAD','C_REVERSAL','D_CARRY','E_ROLLOVER','F_PULLBACK')
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
HORIZONS=(1,4,24,168)
INTERVAL=60
RESEARCH_POLICY='independent_context_v2'
# Exact descriptive observations only, not a broad substring/AI severity override.
from .quality_phase2 import OBS as OBSERVATION_FLAGS,RISK_POLICY


def context_blockers(ctx):
    blockers=[];observations=[]
    for kind in ('fundamental','technical'):
        v=ctx.get(kind,{})
        if v.get('direction') not in ('BUY','SELL','NEUTRAL') or v.get('assessment')!='sufficient':blockers.append(kind+': insufficient/conflicting direction')
        for flag in v.get('risk_flags',[]):
            if flag in OBSERVATION_FLAGS:observations.append(kind+': '+flag)
            else:blockers.append(kind+': '+flag)
    return blockers,observations

def ai_carry(store,primary,symbol,p,now):
    """Use dated manual cash or unknown; never pass disputed MT4 raw cash to AI."""
    ref=current(store,primary,now)
    out=dict(verified=False,zero_unverified=True,settlement_verified=False,source='unavailable')
    if not ref or ref['basis'] not in DAILY_BASES:return out
    try:
        size=p['quote']['contract_size']
        buy,sell=(cash(ref,symbol,s,10000/size,size,primary) for s in ('BUY','SELL'))
        lot_buy,lot_sell=(cash(ref,symbol,s,1,size,primary) for s in ('BUY','SELL'))
        return dict(verified=True,zero_unverified=False,settlement_verified=False,source='operator_reference',
                    basis=ref['basis'],date=ref['date'],currency='JPY',buy_per_10000_day=buy,sell_per_10000_day=sell,
                    buy_per_lot_day=lot_buy,sell_per_lot_day=lot_sell)
    except (ValueError,KeyError,TypeError,ArithmeticError):return out

def cross_features(pairs):
    out={}
    for s,p in pairs.items():
        if not p.get('ready'):continue
        try:
            out[s]={tf:dict(change_pct=round(p['frames'][tf]['change_pct'],4),adx=round(p['frames'][tf]['adx'],2),
                            ema_direction='UP' if p['frames'][tf]['ema20']>p['frames'][tf]['ema50'] else 'DOWN' if p['frames'][tf]['ema20']<p['frames'][tf]['ema50'] else 'FLAT')
                    for tf in ('H1','H4','D1')}
        except (ValueError,KeyError,TypeError,ArithmeticError):continue
    return out

def context_for_ai(store,primary,now,symbol=None):
    try:key=(identity(primary),primary['server'])
    except (ValueError,KeyError,TypeError):return {'status':'unavailable'}
    with store.connect() as db:
        row=db.execute('SELECT at,data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
    if not row or not 0<=now-row['at']<=120:return {'status':'stale_or_missing'}
    x=json.loads(row['data'])
    if x.get('market')!='open':return {'status':'market_not_open'}
    out=dict(status='experimental',asof_utc=row['at'],cross_fx=x.get('cross_fx',{}),forecast_hypotheses=[])
    # Only fresh, holdout-gated hypotheses, limited to one chosen model per symbol/horizon.
    seen=set()
    for m in x.get('models',[]):
        k=(m['symbol'],m['horizon'])
        if k in seen or not m.get('usable') or (symbol and m['symbol']!=symbol) or not 0<=now-m.get('close_utc',0)<=300:continue
        seen.add(k)
        # Fundamental batch keeps its input budget bounded: at most one-hour models.
        if not symbol and m['horizon']!=1:continue
        out['forecast_hypotheses'].append(dict(symbol=m['symbol'],family=m['family'],predictor=m['predictor'],
                    horizon_hours=m['horizon'],predicted_log_bp=round(m['predicted_bp'],3),
                    holdout_count=m['test_count'],holdout_hit=round(m['holdout_hit'],3),origin_utc=m['close_utc']))
    return out

def direction(signal):
    return {'BUY':'BUY','SELL':'SELL','NEUTRAL':'NEUTRAL'}.get(signal,'UNKNOWN')

def series(bars):
    out={}
    for b in bars:
        t=b['t'];v=b['c']
        if type(t)!=int or type(v) not in (float,int) or not math.isfinite(v) or v<=0 or t in out:raise ValueError('Invalid hourly bar')
        out[t]=v
    return out

def logret(a,b):return math.log(b/a)

def regression(rows):
    xs=[r[1] for r in rows];ys=[r[2] for r in rows]
    x=statistics.mean(xs);y=statistics.mean(ys)
    var=sum((v-x)**2 for v in xs);vy=sum((v-y)**2 for v in ys)
    if var<1e-16 or vy<1e-16:raise ValueError('Constant return series')
    cov=sum((a-x)*(b-y) for a,b in zip(xs,ys))
    slope=cov/var
    return y-slope*x,slope,abs(cov/math.sqrt(var*vy))

def forecast(symbol,history,hours):
    """Train-only predictor selection, chronological purged holdout, no current-bar label.
    Broker H1 clocks are shared and exact matching bars only. No weekend interpolation.
    """
    target=history[symbol];last=max(target);delta=hours*3600
    base=dict(symbol=symbol,horizon=hours,bar=last,usable=False)
    choices=[]
    run={}
    for t in sorted(target,reverse=True):run[t]=1+run.get(t+3600,0)
    for name,other in history.items():
        if name==symbol or max(other)!=last or last-3600 not in other:continue
        rows=[(t,logret(other[t-3600],other[t]),logret(target[t],target[t+delta]))
              for t in sorted(target) if t+delta<=last and t in other and t-3600 in other and t+delta in target
              and (hours>4 or run[t]>hours)]
        if len(rows)<80:continue
        cut=rows[int(len(rows)*.7)][0]
        train=[r for r in rows if r[0]+delta<cut];test=[r for r in rows if r[0]>=cut]
        if len(train)<50 or len(test)<20:continue
        try:a,b,strength=regression(train)
        except ValueError:continue
        choices.append((strength,name,a,b,train,test))
    if not choices:return dict(base,reason='Insufficient aligned/purged history')
    strength,name,a,b,train,test=max(choices,key=lambda v:(v[0],v[1]))
    guesses=[a+b*r[1] for r in test]
    mae=statistics.mean(abs(g-r[2]) for g,r in zip(guesses,test))
    baseline=statistics.mean(abs(r[2]) for r in test)
    train_mean=statistics.mean(r[2] for r in train)
    mean_baseline=statistics.mean(abs(train_mean-r[2]) for r in test)
    hit=statistics.mean(float(g*r[2]>0) for g,r in zip(guesses,test))
    independent=[];until=-math.inf
    for guess,row in zip(guesses,test):
        if row[0]>=until:independent.append((guess,row[2]));until=row[0]+delta
    independent_hit=statistics.mean(float(g*y>0) for g,y in independent)
    other=history[name];pred=a+b*logret(other[last-3600],other[last])
    # These gates are fixed research hypotheses. No p-value or calibrated probability.
    stronger_baseline=min(baseline,mean_baseline)
    statistical_gate=stronger_baseline>0 and mae<stronger_baseline*.95 and hit>=.55 and strength>=.15 and abs(pred)<=.05
    usable=statistical_gate and len(independent)>=20 and independent_hit>=.55
    return dict(base,predictor=name,train_count=len(train),test_count=len(test),train_abs_corr=strength,
                holdout_mae_bp=mae*10000,baseline_mae_bp=baseline*10000,train_mean_baseline_mae_bp=mean_baseline*10000,holdout_hit=hit,
                statistical_gate=statistical_gate,nonoverlap_count=len(independent),nonoverlap_hit=independent_hit,
                predicted_bp=pred*10000,usable=usable,reason='' if usable else 'Insufficient nonoverlapping holdout outcomes' if statistical_gate and len(independent)<20 else 'Holdout gate not met')

def evidence(engine,primary,pairs,now,ticks=None):
    history={};closes={};common_offset=None
    for symbol,b in engine.bridges().items():
        try:
            if symbol not in SYMBOLS or not pairs.get(symbol,{}).get('ready'):continue
            q=b.snapshot();offset=b.clock_offset(primary['account'])
            if not q or (q['account'],q['server'])!=(primary['account'],primary['server']) or offset not in (7200,10800):continue
            if abs(q['epoch']-offset-now)>120 or q['quote_age_seconds']>120 or q['age_seconds']>35:continue
            bars=b.bars('H1')
            values=series(bars)
            last=max(values)
            if not 0<=now-(last+3600-offset)<=7200 or last!=pairs[symbol]['frames']['H1']['t']:continue
            if common_offset is None:common_offset=offset
            if offset!=common_offset:continue
            if ticks is not None:
                ticks[symbol]=participation.tick_activity(bars,last)
            history[symbol]=values
            closes[symbol]=(last+3600-offset,last,values[last])
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError):continue
    return history,closes

def ai_context(store,primary,state,symbol,now):
    x=state.get('pairs',{}).get(symbol,{})
    result={}
    for kind in ('fundamental','technical'):
        d=x.get(kind) or {};row=store.latest_decision(kind if symbol=='USDJPY' else kind+':'+symbol)
        if not row or not 0<=now-row['at']<=7200 or abs(row['at']-d.get('at',0))>30 or row['signal']!=d.get('signal') or row['confidence']!=d.get('confidence'):raise ValueError('AI observation stale or missing')
        meta=json.loads(row['metadata'])
        if meta.get('account')!=primary['account'] or meta.get('mode')!='observation' or meta.get('symbol')!=symbol:raise ValueError('AI provenance mismatch')
        from .ai import checked_market_context
        try:
            mc=checked_market_context(meta)
            if any(mc[k]!=d.get(k) for k in mc):raise ValueError('Context provenance mismatch')
        except ValueError:
            mc=dict(market_direction='UNKNOWN',market_assessment='insufficient')
        result[kind]=dict(signal=row['signal'],direction=mc['market_direction'],assessment=mc['market_assessment'],
                          confidence=row['confidence'],leverage=meta.get('suggested_leverage'),risk_flags=meta.get('risk_flags',[]),
                          at=row['at'],decision_id=row['id'],server_verified=meta.get('server')==primary['server'],quality_phase=meta.get('quality_phase'),horizon_forecasts=meta.get('horizon_forecasts'))
    return result

def hypothesis(strategy,side,p,ctx,model):
    sign=1 if side=='BUY' else -1
    h,m=p['frames']['H1'],p['frames']['H4'];fast=p['frames']['M15']
    a=h['atr'];atr_ratio=max(h['atr_ratio'],m['atr_ratio'])
    if not math.isfinite(a) or a<=0 or not math.isfinite(atr_ratio):raise ValueError('Invalid volatility')
    f,t=(ctx.get(k,{}) for k in ('fundamental','technical'))
    opposing='SELL' if side=='BUY' else 'BUY'
    strong_adverse=any(v['adx']>=25 and sign*(v['ema20']-v['ema50'])<0 for v in (h,m))
    aligned=all(sign*(v['ema20']-v['ema50'])>0 for v in (h,m))
    if strategy=='A_TREND':
        if any(v.get('direction')!=side or v.get('assessment')!='sufficient' for v in (f,t)) or not aligned:raise ValueError('AI/EMA direction not aligned')
        if context_blockers(ctx)[0]:raise ValueError('AI context insufficient, conflicting or unresolved risk')
        return None
    # Independent numerical hypotheses, not relaxation of the broker dispatch gate.
    if atr_ratio>1.5:raise ValueError('High volatility')
    if strong_adverse:raise ValueError('Strong adverse trend')
    if context_blockers(ctx)[0]:raise ValueError('AI context insufficient, conflicting or unresolved risk')
    if f.get('direction')==opposing and f.get('confidence',0)>=.65:raise ValueError('Opposing macro direction')
    if strategy=='F_PULLBACK':
        return pullback.signal(side,p['frames'],p.get('pullback_prior',{}),model)['move']
    if strategy=='B_LEAD':
        if not model or not model.get('usable') or sign*model['predicted_bp']<=0:raise ValueError('No validated-direction lead hypothesis')
        return math.expm1(model['predicted_bp']/10000)*h['close']
    if strategy=='C_REVERSAL':
        extreme=(h['rsi']<=35 and h['close']<=h['bb_lower']) if sign>0 else (h['rsi']>=65 and h['close']>=h['bb_upper'])
        turn=sign*fast['change_pct']>0 and sign*(fast['macd']-fast['macd_signal'])>0
        if not extreme or not turn:raise ValueError('No overshoot and reversal confirmation')
        # Partial reversion to middle band, capped at one H1 ATR.
        return sign*min(a,abs(h['bb_middle']-h['close'])*.5)
    if strategy in ('D_CARRY','E_ROLLOVER'):
        if max(h['adx'],m['adx'])>=25 or abs(h['ema20']-h['ema50'])>a:raise ValueError('Not a quiet/range market')
        # Stress scenario: adverse H1 ATR quarter; no claim about probability.
        return -sign*(.10 if strategy=='E_ROLLOVER' else .25)*a
    raise ValueError('Unknown strategy')

def evaluate(strategy,symbol,side,p,c,ctx,model,reference,primary,settings,limits,now):
    blockers,observations=context_blockers(ctx)
    base=dict(strategy=strategy,symbol=symbol,side=side,eligible=False,risk_policy=RISK_POLICY,policy=pullback.POLICY if strategy=='F_PULLBACK' else RESEARCH_POLICY,context_blockers=blockers,context_observations=observations)
    try:
        if not reference or reference['basis'] not in DAILY_BASES:raise ValueError('Daily swap reference unavailable')
        if strategy=='F_PULLBACK' and (not model or not model.get('usable') or not 0<=now-model.get('close_utc',0)<=300):model=None
        move=hypothesis(strategy,side,p,ctx,model)
        h=p['frames']['H1'];sign=1 if side=='BUY' else -1
        setup=pullback.signal(side,p['frames'],p.get('pullback_prior',{}),model) if strategy=='F_PULLBACK' else None
        if setup:
            base['pullback']=setup
            # Avoid chasing a rebound or entering a fresh breakdown after the closed signal.
            if abs((c.ask+c.bid)/2-h['close'])>.35*h['atr']:raise ValueError('Pullback quote moved away from setup')
            if ctx['fundamental']['direction'] not in (side,'NEUTRAL') or ctx['technical']['direction'] not in (side,'NEUTRAL'):raise ValueError('Pullback AI direction opposing')
            if min(ctx['fundamental']['confidence'],ctx['technical']['confidence'])<settings.min_confidence:raise ValueError('Pullback AI confidence insufficient')
        conf=min(ctx['fundamental']['confidence'],ctx['technical']['confidence']) if strategy=='A_TREND' else None
        # Independent research sizing, not the real position's KEEP/CLOSE leverage.
        advisory=2
        h4=p['frames']['H4']
        dynamic=(1 if symbol=='MXNJPY' else 2) if max(h['atr_ratio'],h4['atr_ratio'])>1.5 else (2 if symbol=='MXNJPY' else 3)
        limits=replace(limits,leverage_cap=min(limits.leverage_cap,dynamic))
        if strategy=='A_TREND' and conf<max(TRIAL_CONFIDENCE,settings.min_confidence):raise ValueError('AI confidence insufficient')
        r=research_plan(c,limits,side,h['atr'],advisory,'open',spread_cap_pips=min(2.5,settings.max_spread_pips))
        if strategy=='E_ROLLOVER':
            from .rollover_strategy import scenario as rollover_scenario
            return dict(base,eligible=True,bar=h['t'],plan=r,reference=reference,settlement_verified=False,margin_model='paper_notional_5pct_v1',broker_margin_verified=False,prediction=None,**rollover_scenario(c,r,side,reference,primary,move,now))
        days=settings.swing_days
        # B uses 1h model; do not assign seven days of carry to that prediction.
        # C uses a 24h target; A/D retain the configured swing horizon.
        hours=1 if strategy=='B_LEAD' else pullback.HOURS if strategy=='F_PULLBACK' else 24 if strategy=='C_REVERSAL' else days*24
        credits=hours//24
        daily=cash(reference,symbol,side,r['lots'],c.size,primary)
        swap=daily*credits
        if strategy=='A_TREND':fx=scenario(c,dict(r,equity=limits.equity),side,conf,swap,days)['fx_scenario_jpy']
        else:
            if strategy in ('B_LEAD','C_REVERSAL','F_PULLBACK'):move+=h['close']-(c.ask+c.bid)/2
            fx=(sign*move-(c.ask-c.bid))*c.size*r['lots']*c.quote_to_jpy
        if strategy=='D_CARRY' and daily<=0:raise ValueError('Positive carry required')
        # Positive swap is halved for the D adverse-move eligibility test.
        # Negative carry always charged in full; no ranking multiplier in net.
        stress=fx+(swap*.5 if strategy=='D_CARRY' and swap>0 else swap)
        net=fx+swap;score=fx+SWAP_WEIGHT*swap
        if setup:
            # Stress half of favorable scenario, full spread, full negative carry.
            unit=c.size*r['lots']*c.quote_to_jpy
            stress=(.5*sign*move-(c.ask-c.bid))*unit+(swap*.5 if swap>0 else swap)
            if fx<=0:raise ValueError('Pullback price scenario nonpositive')
            if setup['model_support']:score+=.05*max(0,fx)
        if stress<=0 or net<=0 or score<=0:raise ValueError('Nonpositive unweighted/stress scenario')
        downside=max(0,-daily)*max(1,credits)
        if r['planned_loss_jpy']+downside>limits.equity*min(limits.risk_cap,TRIAL_RISK[symbol])+1e-8:raise ValueError('Combined risk exceeds limit')
        return dict(base,eligible=True,bar=setup['signal_bar'] if setup else h['t'],plan=r,net_jpy=net,fx_jpy=fx,swap_jpy=swap,score_jpy=score,
                    daily_swap=daily,hours=hours,reference=reference,stress_jpy=stress,confidence_proxy=conf,settlement_verified=False,
                    margin_model='paper_notional_5pct_v1',broker_margin_verified=False,
                    prediction=model if strategy=='B_LEAD' else None)
    except (ValueError,KeyError,TypeError,ArithmeticError) as ex:return dict(base,reason=str(ex))

def settle_forecasts(db,key,history,now):
    for row in db.execute("SELECT * FROM strategy_forecasts WHERE account=? AND server=? AND status='pending'",key).fetchall():
        values=history.get(row['symbol'],{});due=row['bar']+row['horizon']*3600
        if due in values:
            actual=logret(row['base_price'],values[due])*10000
            db.execute("UPDATE strategy_forecasts SET actual=?,observed=?,status='observed' WHERE account=? AND server=? AND symbol=? AND bar=? AND horizon=?",
                       (actual,now,*key,row['symbol'],row['bar'],row['horizon']))
        elif values and max(values)>due+7200:
            db.execute("UPDATE strategy_forecasts SET observed=?,status='missing' WHERE account=? AND server=? AND symbol=? AND bar=? AND horizon=?",
                       (now,*key,row['symbol'],row['bar'],row['horizon']))

def mark_book(db,bkey,book,marks,mode,now,day):
    capital=book['capital']
    openrow=db.execute('SELECT * FROM strategy_trades WHERE account=? AND server=? AND strategy=? AND closed IS NULL',bkey).fetchone()
    floating=0;mark_available=True
    if openrow:
        q=marks.get(openrow['symbol'])
        try:
            if not q:raise ValueError('Mark missing')
            q.validate()
            if not math.isclose(q.size,openrow['size']):raise ValueError('Contract changed')
            sign=1 if openrow['side']=='BUY' else -1;price=q.bid if sign>0 else q.ask
            floating=sign*(price-openrow['entry'])*q.size*openrow['lots']*q.quote_to_jpy
            reason='SL' if sign*(price-openrow['sl'])<=0 else 'TP' if sign*(price-openrow['tp'])>=0 else 'TIME' if now>=openrow['deadline'] else None
            trial=db.execute('SELECT * FROM strategy_exit_trials WHERE trade_id=? AND variant=?',(openrow['id'],exits.PRIMARY)).fetchone()
            if trial is not None:
                reason=trial['reason'] if trial['closed'] is not None else None
                if reason:price,floating=trial['exit'],trial['pnl']
            elif json.loads(openrow['detail']).get('exit_policy')==exits.POLICY:
                raise ValueError('Missing primary exit trial')
            elif openrow['strategy']=='E_ROLLOVER':
                from .rollover_strategy import exit_reason
                reason=exit_reason(openrow,q,now,reason)
            if reason and mode in ('open','closing','reopen'):
                # Counterfactual full elapsed days, not broker rollover days.
                swap=openrow['daily_swap']*max(0,int((now-openrow['opened'])//86400))
                if openrow['strategy']=='E_ROLLOVER':
                    from .rollover_strategy import hypothetical_credit
                    swap=hypothetical_credit(openrow,now,reason)
                if trial is not None:swap=trial['hypothetical_swap']
                db.execute('UPDATE strategy_trades SET closed=?,exit=?,pnl=?,hypothetical_swap=?,reason=? WHERE id=?',
                           (trial['closed'] if trial is not None else now,price,floating,swap,reason,openrow['id']))
                openrow=None;floating=0
        except (ValueError,KeyError,TypeError,ArithmeticError):mark_available=False
    realized=db.execute('SELECT COALESCE(SUM(pnl),0) FROM strategy_trades WHERE account=? AND server=? AND strategy=? AND closed IS NOT NULL',bkey).fetchone()[0]
    equity=capital+realized+floating
    daily=book['daily'] if book and book['day']==day else equity
    high=max(book['high'] if book else capital,equity)
    if book and mark_available:
        dd=100*max(0,1-equity/high) if high>0 else 100
        db.execute('UPDATE strategy_books SET day=?,daily=?,high=?,max_dd=MAX(max_dd,?) WHERE account=? AND server=? AND strategy=?',(day,daily,high,dd,*bkey))
    return openrow,mark_available,equity,daily,high

def tick(engine,primary,pairs,state,settings,mode,now=None):
    now=time.time() if now is None else now
    try:account=identity(primary)
    except (ValueError,KeyError,TypeError):return
    key=(account,primary['server']);store=engine.store
    enabled=store.get('strategy_research_enabled_v1')=='true'
    with store.connect() as db:
        last=db.execute('SELECT at FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
    if last and 0<=now-last['at']<INTERVAL:
        # Keep exit monitoring at the existing engine cadence, independent of model recomputation.
        with store.connect() as db:
            opened=db.execute('SELECT 1 FROM strategy_trades WHERE account=? AND server=? AND closed IS NULL',key).fetchone()
            trials=db.execute('SELECT 1 FROM strategy_exit_trials v JOIN strategy_trades t ON t.id=v.trade_id WHERE t.account=? AND t.server=? AND v.closed IS NULL LIMIT 1',key).fetchone()
            pre=db.execute('SELECT 1 FROM disagreement_pre_exits v JOIN strategy_trades t ON t.id=v.trade_id WHERE t.account=? AND t.server=? AND v.closed IS NULL LIMIT 1',key).fetchone()
        if opened or trials or pre:
            marks,_=feeds(engine,primary)
            day=datetime.fromtimestamp(now,JST).date().isoformat()
            with store.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                exits.mark(db,key,marks,mode,now)
                shadow.mark_pre(db,key,marks,mode,now)
                for book in db.execute('SELECT * FROM strategy_books WHERE account=? AND server=?',key).fetchall():
                    mark_book(db,(*key,book['strategy']),book,marks,mode,now,day)
        return
    marks,contracts=feeds(engine,primary)
    from .strategy_external import ingest_local
    local_input=ingest_local(store,now) if mode=='open' else dict(status='market_not_open',accepted=0,rejected=0)
    # No entries or model observations on closed/stale markets.
    ticks={}
    hist,closes=evidence(engine,primary,pairs,now,ticks) if mode=='open' else ({},{})
    observed=participation.observations(now)
    activity={s:participation.pair_inputs(s,observed,ticks.get(s)) for s in SYMBOLS}
    from .local_model_quality import research as local_research
    with store.connect() as db:
        previous=db.execute('SELECT data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
    prior_models=json.loads(previous[0]).get('local_model_research',[]) if previous else []
    origins={s:closes[s][0] for s in hist}
    if prior_models and {m['symbol']:m.get('origin_utc') for m in prior_models}==origins:
        local_models=[dict(m,research_gate_passed=bool(m.get('research_gate_passed') and 0<=now-m.get('origin_utc',0)<=300)) for m in prior_models]
    else:local_models=local_research(hist,closes,now)
    models=[]
    for s in hist:
        for h in HORIZONS:
            m=dict(forecast(s,hist,h),family='MT4_FX',close_utc=closes[s][0])
            if now-closes[s][0]>300:
                m['model_gate_reason']=m['reason'];m.update(usable=False,reason='Forecast origin older than five minutes')
            models.append(m)
    lookup={(v['symbol'],v['horizon']):v for v in models}
    ref=current(store,primary,now)
    contexts={}
    if (state.get('account'),state.get('server'))==key:
        for s in SYMBOLS:
            try:contexts[s]=ai_context(store,primary,state,s,now)
            except (ValueError,KeyError,TypeError,ArithmeticError):pass
    pullback_prior=pullback.evidence(engine,primary,pairs,now) if mode=='open' and hist else {}
    candidates=[];shadow_candidates=[];shadow_errors=[]
    previous_cycle=json.loads(previous[0]) if previous else {}
    prior_contexts={}
    for s,ctx in contexts.items():
        old=previous_cycle.get('directions',{}).get(s,{})
        if old and any(ctx[k].get('decision_id')!=old.get(k,{}).get('decision_id') for k in ('fundamental','technical')):
            prior_contexts[s]=dict(old,observed_at=previous_cycle.get('at'))
        elif s in previous_cycle.get('shadow_prior',{}):prior_contexts[s]=previous_cycle['shadow_prior'][s]
    day=datetime.fromtimestamp(now,JST).date().isoformat()
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        if mode=='open':
            from .strategy_external import cycle as external_cycle
            external=external_cycle(db,key,closes,now,forecast)
            for model in external:
                k=(model['symbol'],model['horizon'])
                if model['usable'] and not lookup.get(k,{}).get('usable'):lookup[k]=model
            settle_forecasts(db,key,hist,now)
            for m in models:
                if 'predicted_bp' in m and 0<=now-m['close_utc']<=300:
                    db.execute('INSERT OR IGNORE INTO strategy_forecasts(account,server,symbol,bar,horizon,issued,base_price,predicted,detail) VALUES(?,?,?,?,?,?,?,?,?)',
                               (*key,m['symbol'],m['bar'],m['horizon'],now,hist[m['symbol']][m['bar']],m['predicted_bp'],json.dumps(m,allow_nan=False)))
        else:external=[]
        exits.mark(db,key,marks,mode,now)
        shadow.mark_pre(db,key,marks,mode,now)
        try:choices=shadow.selection(db,key,now) if enabled and mode=='open' else {}
        except (ValueError,KeyError,TypeError,ArithmeticError) as ex:
            choices={};shadow_errors.append('selection: '+type(ex).__name__+': '+str(ex)[:120])
        for strategy in STRATEGIES+shadow.STRATEGIES:
            is_shadow=strategy in shadow.STRATEGIES
            if is_shadow:db.execute('SAVEPOINT shadow_book')
            try:
                bkey=(*key,strategy)
                book=db.execute('SELECT * FROM strategy_books WHERE account=? AND server=? AND strategy=?',bkey).fetchone()
                if not book and enabled and settings.virtual_capital_jpy in (100000,150000):
                    db.execute('INSERT INTO strategy_books(account,server,strategy,capital,started,day,daily,high) VALUES(?,?,?,?,?,?,?,?)',
                               (*bkey,settings.virtual_capital_jpy,now,day,settings.virtual_capital_jpy,settings.virtual_capital_jpy))
                    book=db.execute('SELECT * FROM strategy_books WHERE account=? AND server=? AND strategy=?',bkey).fetchone()
                capital=book['capital'] if book else settings.virtual_capital_jpy
                if book:openrow,mark_available,equity,daily,high=mark_book(db,bkey,book,marks,mode,now,day)
                else:openrow=None;mark_available=True;equity=daily=high=capital
                last_trade=db.execute('SELECT MAX(opened) FROM strategy_trades WHERE account=? AND server=? AND strategy=?',bkey).fetchone()[0]
                limits=Limits(equity,equity,equity,daily,high,minutes_since_trade=(now-last_trade)/60 if last_trade else settings.min_minutes_between_trades,min_minutes_between_trades=settings.min_minutes_between_trades,
                              leverage_cap=min(settings.portfolio_leverage_cap,3),risk_cap=settings.risk_per_trade_pct/100)
                local=[]
                for s in SYMBOLS:
                    for side in ('BUY','SELL'):
                        row=dict(strategy=strategy,symbol=s,side=side,eligible=False)
                        if mode!='open':row['reason']='Market not open'
                        elif s not in marks:row['reason']='Fresh mark quote unavailable'
                        elif s not in hist:row['reason']='Fresh closed-bar history unavailable'
                        elif s not in contracts:row['reason']='Paper contract validation failed'
                        elif s not in contexts:row['reason']='Fresh AI context unavailable'
                        elif equity<=daily*(1-min(3,settings.daily_loss_limit_pct)/100) or equity<=high*(1-min(8,settings.max_drawdown_pct)/100):row['reason']='Book loss limit'
                        elif strategy=='F_PULLBACK' and s not in pullback_prior:row['reason']='Pullback closed-bar evidence unavailable'
                        else:
                            pair=dict(pairs[s],pullback_prior=pullback_prior[s]) if strategy=='F_PULLBACK' else pairs[s]
                            if strategy in shadow.STRATEGIES:
                                prior=prior_contexts.get(s,{})
                                anchor=None;selected=None
                                if strategy in ('K_PROPAGATION','L_ADAPTIVE'):
                                    try:anchor=shadow.quote_after(db,key,s,contexts[s]['fundamental']['at'],now)
                                    except (ValueError,KeyError,TypeError,ArithmeticError):pass
                                if strategy=='L_ADAPTIVE':
                                    try:selected=choices.get(shadow.regime(pair),{}).get('strategy')
                                    except (ValueError,KeyError,TypeError,ArithmeticError):pass
                                row=shadow.candidate(strategy,s,side,pair,contexts[s],prior,lookup.get((s,1)),contracts[s],ref,primary,settings,limits,now,anchor,selected)
                            else:row=evaluate(strategy,s,side,pair,contracts[s],contexts[s],lookup.get((s,1)),ref,primary,settings,limits,now)
                        source=row.get('selected_strategy') if strategy=='L_ADAPTIVE' else strategy
                        flow=participation.assessment(source,side,activity[s])
                        flow['base_eligible']=row['eligible']
                        row['participation']=flow
                        if row['eligible'] and flow['status']=='veto':
                            row.update(eligible=False,reason='Participation filter: '+', '.join(k for k,v in flow['checks'].items() if v is False))
                        if row['eligible'] and db.execute('SELECT 1 FROM strategy_trades WHERE account=? AND server=? AND strategy=? AND symbol=? AND side=? AND bar=?',(*bkey,s,side,row['bar'])).fetchone():
                            row.update(eligible=False,reason='Signal already simulated')
                        if strategy in STRATEGIES:
                            row['audit']=shadow.audit(row,mode,marks,hist,contracts,contexts,ref,limits,settings,openrow,mark_available,enabled,last_trade,now,pairs.get(s),pullback_prior.get(s),lookup.get((s,1)))
                        else:row.update(policy=shadow.POLICY,execution_enabled=False)
                        local.append(row)
                if enabled and book and not openrow and mark_available and mode=='open' and (not last_trade or now-last_trade>=settings.min_minutes_between_trades*60):
                    eligible=[x for x in local if x['eligible']]
                    if eligible:
                        x=max(eligible,key=lambda v:(v['score_jpy'],v['symbol'],v['side']));c=contracts[x['symbol']];r=x['plan']
                        detail=dict(x,participation_inputs=activity[x['symbol']],participation_sources=observed,exit_policy=exits.POLICY,risk_policy=RISK_POLICY)
                        trade=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                   (*bkey,x['symbol'],x['side'],x['bar'],now,(x['prediction']['close_utc']+3600 if x.get('prediction') else x.get('exit_target',now+x['hours']*3600)),c.ask if x['side']=='BUY' else c.bid,r['lots'],c.size,r['sl'],r['tp'],x['daily_swap'],json.dumps(detail,allow_nan=False)))
                        atr=pairs[x['symbol']]['frames']['H1']['atr']
                        exits.register(db,trade.lastrowid,atr)
                        shadow.register_pre(db,trade.lastrowid,atr)
                (shadow_candidates if strategy in shadow.STRATEGIES else candidates).extend(local)
                if is_shadow:db.execute('RELEASE shadow_book')
            except Exception as ex:
                if not is_shadow:raise
                db.execute('ROLLBACK TO shadow_book')
                db.execute('RELEASE shadow_book')
                shadow_errors.append(strategy+': '+type(ex).__name__+': '+str(ex)[:120])
                shadow_candidates.extend(dict(strategy=strategy,symbol=s,side=side,eligible=False,reason='Shadow evaluation error',policy=shadow.POLICY,execution_enabled=False) for s in SYMBOLS for side in ('BUY','SELL'))
        db.execute('SAVEPOINT shadow_events')
        try:
            shadow.observe_events(db,key,candidates+shadow_candidates+shadow.agreement_control(contexts,now,settings),marks,now,enabled,mode)
            db.execute('RELEASE shadow_events')
        except Exception as ex:
            db.execute('ROLLBACK TO shadow_events');db.execute('RELEASE shadow_events')
            shadow_errors.append('counterfactual: '+type(ex).__name__+': '+str(ex)[:120])
        if mode=='open' and hist:
            hour=int(now//3600)*3600
            db.execute('INSERT OR IGNORE INTO strategy_evaluations VALUES(?,?,?,?,?)',(*key,hour,now,json.dumps(dict(candidates=candidates,shadow_candidates=shadow_candidates,directions=contexts),allow_nan=False)))
        # Persist latest complete candidate set; books/trades/forecasts keep longitudinal history.
        db.execute('INSERT INTO strategy_cycles VALUES(?,?,?,?) ON CONFLICT(account,server) DO UPDATE SET at=excluded.at,data=excluded.data',
                   (*key,now,json.dumps(dict(at=now,participation_inputs=activity,participation_sources=observed,candidates=candidates,shadow_candidates=shadow_candidates,shadow_selection=choices,shadow_errors=shadow_errors,shadow_prior=prior_contexts,models=models+external,local_model_research=local_models,market=mode,directions=contexts,local_external_input=local_input,paper_margin_model=dict(rate=PAPER_MARGIN_RATE,broker_verified=False,account_free_margin_used=False),cross_fx=cross_features(pairs),positions={s:('FLAT' if p.get('positions')==[] else 'LONG' if len(p.get('positions') or [])==1 and p['positions'][0]['side']=='BUY' else 'SHORT' if len(p.get('positions') or [])==1 and p['positions'][0]['side']=='SELL' else 'UNKNOWN') for s,p in pairs.items()}),allow_nan=False)))

def advisory(books,now):
    """A deliberately conservative research comparison, never an order permission."""
    out=dict(status='insufficient_comparable_evidence',strategy=None,execution_enabled=False,
             minimum_closed=30,minimum_elapsed_days=20,
             basis='price_only_positive_and_stressed_hypothetical_net; no verified settlement or full costs')
    exit_policies={p for b in books for p in b.get('exit_policies',[])}
    if len(exit_policies)>1 or any(b.get('mixed_exit_policy',False) for b in books):
        out['status']='mixed_exit_policy_history_review_required';return out
    risk_policies={p for b in books for p in b.get('risk_policies',[])}
    if len(risk_policies)>1:
        out['status']='mixed_risk_policy_history_review_required';return out
    if any(b.get('mixed_policy',False) for b in books):
        out['status']='mixed_policy_history_review_required';return out
    if len(books)!=len(STRATEGIES) or any(b['closed']<30 or b.get('open',0) or now-b['started']<20*86400 for b in books):return out
    if len({b['capital'] for b in books})!=1 or max(b['started'] for b in books)-min(b['started'] for b in books)>60:return out
    eligible=[]
    for b in books:
        swap=b['hypothetical_swap']
        net=b['price_pnl']+(swap*.5 if swap>0 else swap)
        if b['price_pnl']>0 and net>0 and b['max_dd']<=8:
            eligible.append((net/b['capital']/max(1,b['max_dd']),b['strategy']))
    if eligible:out.update(status='research_comparison_only',strategy=max(eligible)[1])
    else:out['status']='no_eligible_strategy'
    return out

def report(store,primary):
    out=dict(enabled=store.get('strategy_research_enabled_v1')=='true',execution_enabled=False,strategies=list(STRATEGIES),books=[],forecasts=[],latest=None,external_status='not_connected',selection=advisory([],time.time()))
    try:key=(identity(primary),primary['server'])
    except (ValueError,KeyError,TypeError):return out
    with store.connect() as db:
        from .strategy_external import summary as external_summary
        out['external']=external_summary(db,key)
        out['exit_research']=exits.report(db,key,STRATEGIES)
        out['pullback_research']=pullback.timing_report(db,key,time.time())
        out['external_status']='prospective_inputs_only'
        out['evaluation_hours']=db.execute('SELECT COUNT(*) FROM strategy_evaluations WHERE account=? AND server=?',key).fetchone()[0]
        cycle=db.execute('SELECT data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
        if cycle:out['latest']=json.loads(cycle['data'])
        counts={}
        for row in db.execute("SELECT json_extract(j.value,'$.strategy') AS strategy, e.hour, MAX(CASE WHEN json_extract(j.value,'$.eligible') THEN 1 ELSE 0 END) AS eligible FROM strategy_evaluations e,json_each(e.data,'$.candidates') j WHERE e.account=? AND e.server=? AND e.hour>=? GROUP BY strategy,e.hour",(*key,time.time()-30*86400)):
            n,w=counts.get(row['strategy'],(0,0));counts[row['strategy']]=(n+1,w+(not row['eligible']))
        for b in db.execute('SELECT * FROM strategy_books WHERE account=? AND server=? ORDER BY strategy',key):
            closed,opened,pnl,swap,wins=db.execute('SELECT COUNT(closed),COUNT(*)-COUNT(closed),COALESCE(SUM(pnl),0),COALESCE(SUM(hypothetical_swap),0),COALESCE(SUM(CASE WHEN pnl>0 THEN 1 ELSE 0 END),0) FROM strategy_trades WHERE account=? AND server=? AND strategy=?',(*key,b['strategy'])).fetchone()
            policies={row[0] or 'legacy' for row in db.execute("SELECT DISTINCT json_extract(detail,'$.policy') FROM strategy_trades WHERE account=? AND server=? AND strategy=?",(*key,b['strategy']))}
            exit_policies={row[0] or 'fixed_tp_legacy' for row in db.execute("SELECT DISTINCT json_extract(detail,'$.exit_policy') FROM strategy_trades WHERE account=? AND server=? AND strategy=?",(*key,b['strategy']))}
            risk_policies={row[0] or 'risk_codes_v1' for row in db.execute("SELECT DISTINCT json_extract(detail,'$.risk_policy') FROM strategy_trades WHERE account=? AND server=? AND strategy=?",(*key,b['strategy']))}
            out['books'].append(dict(risk_policies=sorted(risk_policies),exit_policies=sorted(exit_policies),mixed_exit_policy=len(exit_policies)>1,mixed_policy=bool(policies- {shadow.POLICY if b['strategy'] in shadow.STRATEGIES else pullback.POLICY if b['strategy']=='F_PULLBACK' else RESEARCH_POLICY}),policies=sorted(policies),strategy=b['strategy'],capital=b['capital'],started=b['started'],closed=closed,open=opened,price_pnl=pnl,hypothetical_swap=swap,hypothetical_net=pnl+swap,return_pct_price_only=100*pnl/b['capital'],win_rate=100*wins/closed if closed else None,max_dd=b['max_dd'],observed_hours_30d=counts.get(b['strategy'],(0,0))[0],wait_hours_30d=counts.get(b['strategy'],(0,0))[1],settlement_verified=False))
        out['risk_policy_history']=[dict(row) for row in db.execute("SELECT strategy,COALESCE(json_extract(detail,'$.risk_policy'),'risk_codes_v1') AS risk_policy,COUNT(closed) AS closed,COUNT(*)-COUNT(closed) AS open,COALESCE(SUM(pnl),0) AS price_pnl FROM strategy_trades WHERE account=? AND server=? GROUP BY strategy,risk_policy ORDER BY strategy,risk_policy",key)]
        out['exit_policy_history']=[dict(row) for row in db.execute("""SELECT strategy,COALESCE(json_extract(detail,'$.exit_policy'),'fixed_tp_legacy') AS exit_policy,COALESCE(json_extract(detail,'$.policy'),'legacy') AS entry_policy,COUNT(closed) AS closed,COUNT(*)-COUNT(closed) AS open,COALESCE(SUM(pnl),0) AS price_pnl,COALESCE(SUM(hypothetical_swap),0) AS hypothetical_swap FROM strategy_trades WHERE account=? AND server=? GROUP BY strategy,exit_policy,entry_policy ORDER BY strategy,exit_policy,entry_policy""",key)]
        out['recent_trades']=[dict(row) for row in db.execute("SELECT strategy,symbol,side,lots,opened,entry,sl,tp,closed,exit,pnl,hypothetical_swap,reason,COALESCE(json_extract(detail,'$.policy'),'legacy') AS policy,COALESCE(json_extract(detail,'$.exit_policy'),'fixed_tp_legacy') AS exit_policy FROM strategy_trades WHERE account=? AND server=? ORDER BY id DESC LIMIT 20",key)]
        for s in SYMBOLS:
            for h in HORIZONS:
                n,mae,hit=db.execute("SELECT COUNT(*),AVG(ABS(predicted-actual)),AVG(CASE WHEN predicted*actual>0 THEN 100.0 ELSE 0.0 END) FROM strategy_forecasts WHERE account=? AND server=? AND symbol=? AND horizon=? AND status='observed'",(*key,s,h)).fetchone()
                out['forecasts'].append(dict(symbol=s,horizon=h,family='MT4_FX',count=n,mae_bp=mae,hit_pct=hit))
        for row in db.execute("SELECT symbol,horizon,family,COUNT(*) AS n,AVG(ABS(predicted-actual)) AS mae,AVG(CASE WHEN predicted*actual>0 THEN 100.0 ELSE 0.0 END) AS hit FROM strategy_external_forecasts WHERE account=? AND server=? AND status='observed' GROUP BY symbol,horizon,family",key):
            out['forecasts'].append(dict(symbol=row['symbol'],horizon=row['horizon'],family=row['family'],count=row['n'],mae_bp=row['mae'],hit_pct=row['hit']))
        # New hourly candidate snapshots are kept separate from legacy A-F.
        for b in out['books']:
            if b['strategy'] in shadow.STRATEGIES:
                n,w=db.execute("SELECT COUNT(*),COALESCE(SUM(CASE WHEN eligible=0 THEN 1 ELSE 0 END),0) FROM (SELECT e.hour,MAX(CASE WHEN json_extract(j.value,'$.eligible') THEN 1 ELSE 0 END) AS eligible FROM strategy_evaluations e,json_each(e.data,'$.shadow_candidates') j WHERE e.account=? AND e.server=? AND e.hour>=? AND json_extract(j.value,'$.strategy')=? GROUP BY e.hour)",(*key,time.time()-30*86400,b['strategy'])).fetchone()
                b.update(observed_hours_30d=n,wait_hours_30d=w)
        out['shadow_research']=shadow.report(db,key,out['latest'] or {},out['books'],time.time())
        out['shadow_research']['recent_trades']=[r for r in out['recent_trades'] if r['strategy'] in shadow.STRATEGIES]
        out['recent_trades']=[r for r in out['recent_trades'] if r['strategy'] in STRATEGIES]
        out['books']=[b for b in out['books'] if b['strategy'] in STRATEGIES]
    out['selection']=advisory(out['books'],time.time())
    return out

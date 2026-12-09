"""Read-only decision diagnostics and prospective quote-based evaluation.
Never dispatch, override a trade gate, fabricate releases or backfill quotes.
"""
import json,math,time,statistics,bisect
from collections import Counter,defaultdict
from datetime import datetime
from .official_swap import JST
from .manual_swap import identity

POLICY='ai_quality_v1'
HORIZONS=(15,60,240,1440,10080)
SYMBOLS=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
from .quality_phase2 import OBS,CRITICAL,UNRESOLVED,risk
FRAME_SECONDS={'M5':300,'M15':900,'H1':3600,'H4':14400,'D1':86400}

def classify_context(direction,assessment,flags):
    items=[dict(code=f,level=risk(f),known=f in OBS or f in CRITICAL or f in UNRESOLVED) for f in flags if isinstance(f,str)]
    if direction not in ('BUY','SELL','NEUTRAL') or assessment!='sufficient':
        items.append(dict(code='DIRECTION_'+str(assessment),level=2,known=True))
    return dict(level=max((x['level'] for x in items),default=0),items=items,blocking=any(x['level']>=2 for x in items))

def frame_context(frames):
    out={}
    for tf,v in frames.items():
        if tf not in (*FRAME_SECONDS,'W1','MN1'):continue
        try:
            a,b,atr,adx,rsi,macd,signal=(v[k] for k in ('ema20','ema50','atr','adx','rsi','macd','macd_signal'))
            if not all(math.isfinite(x) for x in (a,b,atr,adx,rsi,macd,signal)) or atr<=0:continue
            out[tf]=dict(trend='UP' if a>b else 'DOWN' if a<b else 'FLAT',regime='TREND' if adx>=25 else 'WEAK_TREND_OR_RANGE',
                ema_gap_atr=round((a-b)/atr,3),momentum='UP' if macd>signal else 'DOWN' if macd<signal else 'FLAT',
                rsi=round(rsi,2),volatility='HIGH' if v.get('atr_ratio',1)>1.5 else 'NORMAL')
            out[tf].update({k:v[k] for k in ('ema20_slope_atr','ema50_slope_atr','macd_hist_change_atr','rsi_change','band_width_ratio','support_distance_atr','resistance_distance_atr') if k in v})
        except (KeyError,TypeError,ArithmeticError):continue
    return out

def balance_headlines(headlines,pairs,now):
    from .fundamental import title_key
    # One fresh relevant item per currency first; preserve priority events then official sources.
    rows=[];seen=set()
    for a in headlines:
        try:
            if not 0<=now-a['at']<=72*3600 or not a.get('title'):continue
            k=title_key(a)
            if k in seen:continue
            seen.add(k)
            # Direct issuer coverage is not the same as cross-market relevance.
            direct={'www.federalreserve.gov':['USD'],'www.bls.gov':['USD'],'www.boj.or.jp':['JPY'],'www.banxico.org.mx':['MXN'],'www.rba.gov.au':['AUD'],'www.abs.gov.au':['AUD'],'www.inegi.org.mx':['MXN'],'en.www.inegi.org.mx':['MXN']}
            rows.append(dict(a,direct_currencies=direct.get(a.get('source'),a.get('currencies',[]))))
        except (KeyError,TypeError,ValueError):continue
    chosen=[];used=set()
    def add(a):
        k=title_key(a)
        if k not in used:used.add(k);chosen.append(a)
    for cur in ('USD','JPY','MXN','AUD'):
        matches=[a for a in rows if cur in a.get('direct_currencies',[])]
        if matches:add(max(matches,key=lambda a:(bool(a.get('official')),a['at'])))
    for a in rows:add(a)
    return chosen

def coverage(headlines,pairs,now):
    return {s:dict(count=sum(bool(set(a.get('currencies',[]))&{s[:3],s[3:]}) for a in headlines),
        base_count=sum(s[:3] in a.get('direct_currencies',a.get('currencies',[])) for a in headlines),
        quote_count=sum(s[3:] in a.get('direct_currencies',a.get('currencies',[])) for a in headlines),
        latest_age_seconds=min([round(now-a['at']) for a in headlines if set(a.get('currencies',[]))&{s[:3],s[3:]} and 0<=now-a['at']<=72*3600],default=None)) for s in pairs}

def source_health(store,now):
    rows=json.loads(store.get('rss_sources_v2','{}'))
    return [dict(source=url.split('/')[2],attempt=x.get('attempt'),success=x.get('success'),
        age_seconds=round(now-x['success']) if x.get('success') else None,
        stale=not x.get('success') or now-x['success']>3600,
        blocked_until=x.get('blocked_until'),errors=x.get('errors',[]),cached_count=len(x.get('articles',[])),
        attempts=x.get('attempt_count'),successes=x.get('success_count')) for url,x in rows.items()]

def register_macro(store,body,now=None):
    now=time.time() if now is None else now
    required={'currency','indicator','release_utc','consensus','actual','previous','unit','source','permission_confirmed'}
    if not isinstance(body,dict) or set(body)!=required or body['permission_confirmed'] is not True:raise ValueError('Explicit data permission and complete release fields required')
    cur=body['currency'];label=body['indicator'];source=body['source'];unit=body['unit']
    if cur not in ('USD','JPY','MXN','AUD','CNY') or any(not isinstance(x,str) or not 1<=len(x.strip())<=120 for x in (label,source,unit)):raise ValueError('Invalid macro release identity')
    dt=datetime.fromisoformat(body['release_utc'].replace('Z','+00:00'))
    if dt.tzinfo is None:raise ValueError('Release timezone required')
    at=dt.timestamp()
    if not 0<=now-at<=86400:raise ValueError('Release must be observed within 24 hours; no backdated ingestion')
    for k in ('actual','consensus','previous'):
        v=body[k]
        if v is None and k!='actual':continue
        if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e12:raise ValueError('Invalid macro value')
    data=dict(body,surprise=None if body['consensus'] is None else body['actual']-body['consensus'],observed=now,source_verified=False)
    with store.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        old=db.execute('SELECT data FROM ai_macro_releases WHERE currency=? AND indicator=? AND released=?',(cur,label,at)).fetchone()
        if old:
            prev=json.loads(old['data'])
            if any(prev[k]!=data[k] for k in required):raise ValueError('Immutable release conflict')
        else:db.execute('INSERT INTO ai_macro_releases VALUES(?,?,?,?,?)',(cur,label,at,now,json.dumps(data,ensure_ascii=False,allow_nan=False)))
    return dict(registered=True,execution_enabled=False)

def market_inputs(store,now,symbol=None):
    from .economic_calendar import upcoming
    from .strategy_external import SERIES
    with store.connect() as db:
        macro=[json.loads(x[0]) for x in db.execute('SELECT data FROM ai_macro_releases WHERE observed<=? AND released>=? ORDER BY released DESC LIMIT 20',(now,now-72*3600))]
        indexes=[]
        for s in SERIES:
            r=db.execute('SELECT * FROM strategy_external WHERE series=? AND observed<=? AND close_utc<=? ORDER BY close_utc DESC LIMIT 1',(s,now,now)).fetchone()
            if r:
                row=dict(r);row['age_seconds']=round(now-r['close_utc']);row['fresh']=row['age_seconds']<=7200
                if row['fresh']:indexes.append(row)
    cur=set((symbol[:3],symbol[3:],'USD','CNY')) if symbol else None
    if cur:macro=[x for x in macro if x['currency'] in cur]
    cal=upcoming(store,now)
    return dict(macro=macro[:8],indices=indexes,calendar=dict(stale=cal['stale'],source=cal['source'],events=[e for e in cal['events'] if e['at']<=now+86400][:5]),
                basis='operator-permitted observations only; no invented actual/consensus; absence is unknown')

def record_quote(db,s,now):
    try:
        if s['demo']!=1 or s['server']!='RakutenSecurities-Demo' or s['symbol'] not in SYMBOLS or not 0<=s['age_seconds']<=35 or not 0<=s['quote_age_seconds']<=120:return
        bid,ask=s['bid'],s['ask']
        if not all(math.isfinite(v) for v in (bid,ask)) or not 0<bid<ask:return
        # First actual observation of each minute; keep true observation timestamp.
        db.execute('INSERT OR IGNORE INTO ai_quality_quotes VALUES(?,?,?,?,?,?,?)',(s['account'],s['server'],s['symbol'],int(now//60),now,bid,ask))
    except (KeyError,TypeError,ValueError,ArithmeticError):return

def outcome(quotes,at,side,horizon,now,sl_distance=None,tp_distance=None):
    # Never use an observation before the completed decision or interpolate across gaps.
    if side not in ('BUY','SELL','NEUTRAL','UNKNOWN'):return dict(status='invalid')
    start=bisect.bisect_left(quotes,at,key=lambda q:q['at'])
    end_at=at+horizon*60
    if now<end_at:return dict(status='pending')
    end=bisect.bisect_left(quotes,end_at,key=lambda q:q['at'])
    if start>=len(quotes) or end>=len(quotes) or quotes[start]['at']-at>120 or quotes[end]['at']-end_at>120 or quotes[end]['at']>now or start>=end:return dict(status='missing_quote')
    window=quotes[start:end+1]
    # Endpoint direction remains measurable across a weekend. Path extrema and
    # barrier ordering are unknown when observations have a gap.
    path_complete=not any(b['at']-a['at']>180 for a,b in zip(window,window[1:]))
    entry=(window[0]['bid']+window[0]['ask'])/2
    last=(window[-1]['bid']+window[-1]['ask'])/2
    ret=10000*(last/entry-1);sign=1 if side=='BUY' else -1 if side=='SELL' else 0
    if not sign:return dict(status='observed',path_complete=path_complete,move_bp=ret,hit=None,neutral_abs_move_bp=abs(ret))
    executable=window[0]['ask'] if sign>0 else window[0]['bid']
    moves=[sign*((q['bid'] if sign>0 else q['ask'])-executable) for q in window]
    if not path_complete:return dict(status='observed',path_complete=False,move_bp=ret,hit=sign*ret>0,net_spread_bp=10000*moves[-1]/executable,barrier_available=False)
    first=None
    if sl_distance is not None and tp_distance is not None:
        first=next(('SL' if m<=-sl_distance else 'TARGET' for m in moves if m<=-sl_distance or m>=tp_distance),None)
    return dict(status='observed',path_complete=True,move_bp=ret,hit=sign*ret>0,net_spread_bp=10000*moves[-1]/executable,
        mfe_bp=10000*max(0,max(moves))/executable,mae_bp=10000*min(0,min(moves))/executable,
        first_touch=first,barrier_available=sl_distance is not None and tp_distance is not None)

def evaluate_rows(rows,quotes,now,horizon_specific=False):
    grouped=defaultdict(list);cal=defaultdict(list);holds=defaultdict(list)
    statuses=Counter();last_independent={}
    for r in sorted(rows,key=lambda x:x['at']):
        meta=r['metadata'];s=meta['symbol'];kind=r['kind'].split(':')[0];side=meta.get('market_direction','UNKNOWN')
        confidence=r['confidence'];barriers=meta.get('quality_barriers',{})
        for h in HORIZONS:
            if horizon_specific:
                from .quality_phase2 import forecasts
                f=forecasts(meta.get('horizon_forecasts'))[str(h)]
                side,confidence=f['direction'],f['confidence']
                result=outcome(quotes.get(s,[]),r['at'],side,h,now)
            else:result=outcome(quotes.get(s,[]),r['at'],side,h,now,barriers.get('sl'),barriers.get('tp'))
            statuses[result['status']]+=1
            if result['status']!='observed':continue
            key=(s,kind,h);grouped[key].append(result)
            if (side in ('NEUTRAL','UNKNOWN') if horizon_specific else r['signal']=='HOLD'):holds[key].append(abs(result['move_bp']))
            if result['hit'] is not None and r['at']>=last_independent.get(key,-math.inf):
                last_independent[key]=r['at']+h*60
                bucket=min(9,max(0,int(confidence*10)))
                cal[(s,kind,h,bucket)].append((confidence,result['hit']))
    out=[]
    for (s,k,h),rs in sorted(grouped.items()):
        ds=[r for r in rs if r['hit'] is not None];ps=[r for r in ds if r.get('path_complete')];bs=[r for r in ps if r['barrier_available']]
        out.append(dict(symbol=s,kind=k,horizon_minutes=h,observed=len(rs),directional=len(ds),
            hit_pct=100*sum(r['hit'] for r in ds)/len(ds) if ds else None,
            complete_directional_paths=len(ps),gapped_paths=sum(not r.get('path_complete') for r in rs),
            mean_mfe_bp=statistics.mean(r['mfe_bp'] for r in ps) if ps else None,
            mean_mae_bp=statistics.mean(r['mae_bp'] for r in ps) if ps else None,
            mean_net_spread_bp=statistics.mean(r['net_spread_bp'] for r in ds) if ds else None,
            barrier_count=len(bs),target_first=sum(r['first_touch']=='TARGET' for r in bs),sl_first=sum(r['first_touch']=='SL' for r in bs),
            hold_count=len(holds[(s,k,h)]),hold_mean_abs_move_bp=statistics.mean(holds[(s,k,h)]) if holds[(s,k,h)] else None))
    return dict(status_counts=dict(statuses),groups=out,calibration=[dict(symbol=s,kind=k,horizon_minutes=h,bucket=b*10,count=len(rs),
        mean_confidence_pct=100*statistics.mean(x[0] for x in rs),hit_pct=100*statistics.mean(x[1] for x in rs),
        calibrated_confidence_pct=100*statistics.mean(x[1] for x in rs) if len(rs)>=30 else None)
        for (s,k,h,b),rs in sorted(cal.items())],basis='prospective sampled executable quotes, spread only; gapped paths excluded from extrema and barriers; direction hit is not trade win; HOLD movement is descriptive; calibration nonoverlap per pair/kind/horizon, not execution permission')

def report(store,primary,settings,now=None):
    now=time.time() if now is None else now
    month=datetime.fromtimestamp(now,JST).strftime('%Y-%m')
    out=dict(policy=POLICY,execution_enabled=False,source_health=source_health(store,now),market_inputs=market_inputs(store,now),macro_local=json.loads(store.get('ai_macro_local_status','{}')),
        budget=store.budget_breakdown(month,settings.monthly_api_budget_jpy),review_model=settings.ai_quality_review_model,baseline_model=settings.model,baseline_model_retirement_notice='gpt-4.1-mini-2025-04-14: 2027-01-14; verify migration before shutdown',quality_review_enabled=settings.ai_quality_review_enabled,
        scope='active demo account/server; 30 days, latest 500 decisions; new exact quote evidence only')
    try:key=(identity(primary),primary['server'])
    except (ValueError,KeyError,TypeError):return dict(out,status='account_unavailable')
    with store.connect() as db:
        row=db.execute('SELECT data FROM strategy_cycles WHERE account=? AND server=?',key).fetchone()
        cycle=json.loads(row[0]) if row else {}
        candidates=cycle.get('candidates',[])
        out['candidate_count']=len(candidates);out['eligible']=sum(bool(x.get('eligible')) for x in candidates)
        out['excluded_reasons']=dict(Counter(x.get('reason','unknown') for x in candidates if not x.get('eligible')))
        out['candidate_blockers']=dict(Counter(b for x in candidates for b in x.get('context_blockers',[])))
        out['candidate_observations']=dict(Counter(b for x in candidates for b in x.get('context_observations',[])))
        out['contexts']={s:{k:dict(direction=v.get('direction'),assessment=v.get('assessment'),confidence=v.get('confidence'),risk=classify_context(v.get('direction'),v.get('assessment'),v.get('risk_flags',[]))) for k,v in kinds.items()} for s,kinds in cycle.get('directions',{}).items()}
        out['models']=cycle.get('local_model_research',[])
        out['lead_models']=[{k:m.get(k) for k in ('symbol','horizon','family','usable','reason','nonoverlap_count')} for m in cycle.get('models',[])]
        out['api_72h']=[dict(r) for r in db.execute("SELECT kind,status,COUNT(*) AS calls,SUM(COALESCE(actual_jpy,reserve_jpy)) AS jpy FROM ledger WHERE at>=? GROUP BY kind,status",(now-259200,))]
        out['warnings_72h']=[dict(r) for r in db.execute("SELECT kind,COUNT(*) AS count FROM events WHERE at>=? AND level IN ('WARN','WARNING','ERROR') GROUP BY kind ORDER BY count DESC",(now-259200,))]
        rows=[dict(r) for r in db.execute("""SELECT id,at,kind,signal,confidence,metadata FROM decisions
            WHERE at>=? AND at<=? AND json_extract(metadata,'$.account')=? AND json_extract(metadata,'$.mode')='observation' ORDER BY at DESC,id DESC LIMIT 500""",(now-30*86400,now,key[0]))]
        verified=[];legacy=0
        for r in rows:
            meta=json.loads(r['metadata'])
            if meta.get('server')!=key[1] or meta.get('quality_policy')!=POLICY:legacy+=1;continue
            if meta.get('symbol') not in SYMBOLS:continue
            r['metadata']=meta;verified.append(r)
        out['legacy_excluded']=legacy
        # Audit the latest actual submitted inputs per symbol/analysis, not just cache size.
        out['decision_inputs']={}
        for r in verified:
            meta=r['metadata'];s=meta['symbol'];kind=r['kind'].split(':')[0]
            k=s+':'+kind
            if k in out['decision_inputs']:continue
            e=meta.get('evidence',{})
            out['decision_inputs'][k]=dict(at=r['at'],age_seconds=round(now-r['at']),direction=meta.get('market_direction'),assessment=meta.get('market_assessment'),
                coverage=e.get('headline_coverage',{}).get(s),timeframes=e.get('timeframe_context'),long_frame_status=e.get('long_frame_status'),quality_phase=meta.get('quality_phase'),horizon_forecasts=meta.get('horizon_forecasts'),market_input_present='quality_market_inputs' in e,
                risk=classify_context(meta.get('market_direction'),meta.get('market_assessment'),meta.get('risk_flags',[])))
        quotes={s:[dict(r) for r in db.execute('SELECT at,bid,ask FROM ai_quality_quotes WHERE account=? AND server=? AND symbol=? AND at>=? AND at<=? ORDER BY at',(*key,s,now-30*86400,now))] for s in SYMBOLS}
        reviews=[dict(r) for r in db.execute('SELECT r.*,COALESCE(m.model,\'gpt-5.4-mini\') AS model FROM ai_quality_reviews r LEFT JOIN ai_quality_review_models m ON m.decision_id=r.decision_id WHERE r.account=? AND r.server=? ORDER BY r.at DESC LIMIT 50',key)]
        out['reviews']=[{k:r[k] for k in ('decision_id','at','symbol','model','status','cost_jpy','base_direction','review_direction','reason')} for r in reviews]
        compare=[]
        for r in reviews:
            if r['status']!='completed':continue
            for h in HORIZONS:
                a=outcome(quotes[r['symbol']],r['at'],r['base_direction'],h,now);b=outcome(quotes[r['symbol']],r['at'],r['review_direction'],h,now)
                if a['status']=='observed' and b['status']=='observed':compare.append(dict(model=r['model'],horizon_minutes=h,base_hit=a['hit'],review_hit=b['hit'],base_move_bp=a.get('net_spread_bp'),review_move_bp=b.get('net_spread_bp')))
        out['review_comparison']={model+':'+str(h):dict(count=len(rs),base_directional=sum(x['base_hit'] is not None for x in rs),review_directional=sum(x['review_hit'] is not None for x in rs),
            base_hits=sum(x['base_hit'] is True for x in rs),review_hits=sum(x['review_hit'] is True for x in rs)) for model in sorted({x['model'] for x in compare}) for h in HORIZONS if (rs:=[x for x in compare if x['model']==model and x['horizon_minutes']==h])}
    from .quality_comparison import report as phase2_report
    out['phase2']=phase2_report(verified,quotes,now,cycle.get('models',[]))
    out['evaluation']=evaluate_rows(verified,quotes,now);out['quote_counts']={s:len(q) for s,q in quotes.items()}
    total=sum(r['jpy'] or 0 for r in out['api_72h']);normal=sum(r['jpy'] or 0 for r in out['api_72h'] if r['kind']!='quality_review')
    # Projection only; startup/quiet market periods are not representative.
    out['budget_projection']=dict(total_30d_jpy=round(total*10,2),normal_30d_jpy=round(normal*10,2),review_cap_jpy=settings.monthly_api_budget_jpy*.05,
        increase_consideration=total*10>settings.monthly_api_budget_jpy,basis='72h linear projection; reservations included, not invoice or automatic increase')
    return dict(out,status='ok')


def ingest_macro_local(store,now=None):
    """Optional provider-produced local JSON, explicit permission; no network fetch."""
    import os
    from pathlib import Path
    now=time.time() if now is None else now
    raw=os.environ.get('FXII_MACRO_FILE','')
    if not raw or os.environ.get('FXII_MACRO_PERMISSION')!='1':return dict(status='disabled',accepted=0,rejected=0)
    try:
        p=Path(raw)
        if not p.is_absolute() or raw.startswith(('\\\\','//')):raise ValueError('Absolute local path required')
        if not 0<=now-p.stat().st_mtime<=86400:raise ValueError('Stale macro file')
        with p.open('rb') as f:raw_data=f.read(65537)
        if len(raw_data)>65536:raise ValueError('Oversize macro file')
        data=json.loads(raw_data)
        if not isinstance(data,list) or not 1<=len(data)<=50:raise ValueError('Invalid macro list')
    except (OSError,ValueError,TypeError,UnicodeError):return dict(status='invalid_or_unavailable',accepted=0,rejected=0)
    accepted=rejected=0
    for body in data:
        try:register_macro(store,body,now);accepted+=1
        except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError):rejected+=1
    return dict(status='local_file',accepted=accepted,rejected=rejected)

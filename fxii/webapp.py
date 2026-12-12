"""Loopback-only dashboard with per-install CSRF token and strict local origin checks."""
from __future__ import annotations
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from .config import bootstrap, home
from .multi_engine import MultiEngine, get_state, decision_key
from .portfolio import Observer

@asynccontextmanager
async def lifespan(application):
    bootstrap()
    from .demo_transport import revoke
    revoke(engine)
    application.state.stopping=False
    from .notification_policy import activate
    activate(engine.store)
    engine.store.event('INFO','system','Fx_II local dashboard started (demo mode only)')
    from .line_notify import Worker
    worker=Worker(engine.store)
    from .resources import ResourceWorker
    resources=ResourceWorker(engine.store)
    from .nextgen_research import Worker as NextgenWorker
    nextgen=NextgenWorker(engine,home()/'nextgen-research.sqlite3')
    engine.start();worker.start();resources.start();nextgen.start()
    try:yield
    finally:
        application.state.stopping=True
        nextgen.stop();resources.stop();worker.stop();engine.stop()
        engine.store.event('INFO','shutdown','Shutdown requested; workers signalled')

app=FastAPI(title='Fx_II Demo Forward Test',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
engine=MultiEngine()
static=Path(__file__).parent/'static'
app.mount('/static',StaticFiles(directory=static),name='static')


@app.middleware('http')
async def local_guard(request:Request,call_next):
    host=request.headers.get('host','')
    origin=request.headers.get('origin','')
    if host not in ('127.0.0.1:8765','localhost:8765') or (origin and origin not in ('http://127.0.0.1:8765','http://localhost:8765')):
        return JSONResponse(status_code=403,content={'detail':'Localhost origin only'})
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response


def auth(x_fxii_token:str|None=Header(default=None)):
    token=(home()/'ui_token.txt').read_text(encoding='ascii').strip()
    if not x_fxii_token or not secrets.compare_digest(token,x_fxii_token):
        raise HTTPException(status_code=401,detail='Invalid local UI token')


@app.get('/')
def index():return FileResponse(static/'index.html')


@app.get('/api/bootstrap')
def ui_bootstrap(request:Request):
    # Browser same-origin policy prevents other websites reading this token.
    if request.headers.get('sec-fetch-site') not in (None,'none','same-origin'):
        raise HTTPException(403,'Same-origin only')
    return {'token':(home()/'ui_token.txt').read_text(encoding='ascii').strip()}


def sse_frame(event,payload):
    import json
    return 'event: '+event+'\ndata: '+json.dumps(payload,separators=(',',':'))+'\n\n'

@app.get('/api/stream',dependencies=[Depends(auth)])
async def stream(request:Request):
    import asyncio,json,time
    from starlette.concurrency import run_in_threadpool
    def revision():
        # File mtimes and SQLite latest ids; no AI or network calls.
        files=[]
        for b in engine.bridges().values():
            for name in ('state.csv','positions.csv','clock.csv','bars_M5.csv','bars_M15.csv','bars_H1.csv','bars_H4.csv','bars_D1.csv','bars_W1.csv','bars_MN1.csv'):
                try:files.append((str(b.path/name),(b.path/name).stat().st_mtime_ns))
                except OSError:files.append((str(b.path/name),0))
        with engine.store.connect() as db:
            ids=[db.execute('SELECT COALESCE(MAX(id),0) FROM '+t).fetchone()[0] for t in ('events','decisions','ledger','line_outbox')]
            line=tuple(db.execute("SELECT COUNT(*),COALESCE(SUM(attempts),0),COALESCE(SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END),0) FROM line_outbox").fetchone())
        return files,ids,line,engine.store.get('line_provider_v2',''),engine.store.get('multi_v030','')
    async def events():
        last=None;beat=0
        while not getattr(request.app.state,'stopping',False) and not await request.is_disconnected():
            now=time.monotonic()
            try:r=await run_in_threadpool(revision)
            except Exception:r=None
            if r is not None and (r!=last or now-beat>=15):
                yield sse_frame('refresh',{'at':time.time()})
                last=r;beat=now
            elif now-beat>=15:
                yield sse_frame('degraded',{})
            await asyncio.sleep(5)
    return StreamingResponse(events(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no','Cache-Control':'no-store'})


@app.get('/api/status',dependencies=[Depends(auth)])
def status():
    out=engine.status()
    out['deployment_revision']=deployment_revision()
    return out

from functools import lru_cache
@lru_cache(maxsize=1)
def deployment_revision():
    import subprocess
    try:
        result=subprocess.run(['git','rev-parse','HEAD'],cwd=Path(__file__).resolve().parent.parent,
            capture_output=True,text=True,timeout=3,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        sha=result.stdout.strip()
        return sha if len(sha)==40 and all(c in '0123456789abcdef' for c in sha) else None
    except (OSError,subprocess.SubprocessError):return None


@app.get('/api/gmail',dependencies=[Depends(auth)])
def gmail_status():
    from .gmail_notify import status
    return status(engine.store)

@app.post('/api/gmail/test',dependencies=[Depends(auth)])
def gmail_test():
    from .gmail_notify import deliver
    return deliver(engine.store,'test',[],'手動接続確認')

@app.get('/api/line',dependencies=[Depends(auth)])
def line_status():
    from .line_notify import status
    return status(engine.store)

@app.post('/api/line/test',dependencies=[Depends(auth)])
def line_test():
    raise HTTPException(409,'LINEはポジション変化専用です。接続テストはGmailを使用してください。')

@app.get('/api/journal',dependencies=[Depends(auth)])
def journal(limit:int=500,level:str='ALL',before:int=0):
    from .line_notify import safe_text
    if not 1<=limit<=1000 or before<0 or level not in ('ALL','INFO','WARN','ERROR','CRITICAL'):raise HTTPException(422,'Invalid journal filter')
    clauses=[];params=[]
    if before:clauses.append('id<?');params.append(before)
    if level!='ALL':
        clauses.append("level IN ('WARN','WARNING')" if level=='WARN' else 'level=?')
        if level!='WARN':params.append(level)
    where=' WHERE '+' AND '.join(clauses) if clauses else ''
    with engine.store.connect() as db:
        rows=[dict(r) for r in db.execute('SELECT id,at,level,kind,message FROM events'+where+' ORDER BY id DESC LIMIT ?',(*params,limit+1))]
    more=len(rows)>limit;rows=rows[:limit]
    for r in rows:r['message']=safe_text(r['message'])
    return {'events':rows,'next_before':rows[-1]['id'] if more else None}

@app.get('/api/portfolio',dependencies=[Depends(auth)])
def portfolio():
    from .portfolio import overview
    out=overview(engine.bridge)
    from .broker_evidence import inspect_audusd
    aud=engine.bridges().get('AUDUSD')
    if aud:
        try:base=engine.bridge.snapshot()
        except (ValueError,OSError):base=None
        out['pairs'].append(inspect_audusd(aud,base))
    import json,time
    from .market import market_state
    out['market_mode']=market_state(engine.store,time.time())
    out['health']=json.loads(engine.store.get('pair_health_v1','{}'))
    out['resources']=json.loads(engine.store.get('resource_latest_v1','{}'))
    out['news_sources']=[dict(host=__import__('urllib.parse',fromlist=['urlparse']).urlparse(k).hostname,attempt=v.get('attempt'),success=v.get('success'),count=len(v.get('articles',[])),errors=v.get('errors',[]),blocked_until=v.get('blocked_until')) for k,v in json.loads(engine.store.get('rss_sources_v2','{}')).items()]
    state=get_state(engine.store)
    out['monitor']={k:v for k,v in state.items() if k not in ('seen','pairs')}
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    if not primary or state.get('account')!=primary['account'] or state.get('server')!=primary['server']:state={}
    from .official_swap import cached,decorate
    official=cached(engine.store)
    for p in out['pairs']:decorate(p,official,primary)
    from .pair_history import view
    for p in out['pairs']:
        s=p['symbol'];x=state.get('pairs',{}).get(s,{})
        p['fundamental']=x.get('fundamental');p['review_reasons']=x.get('review_reasons',[])
        p['pending_triggers']=x.get('pending',[])
        p['technical']=x.get('technical')
        p['performance']=view(engine.store,primary,s,1)['performance']
    from .shadow_risk import report
    from .config import load_settings
    from .economic_calendar import upcoming
    out['calendar']=upcoming(engine.store)
    from .broker_evidence import diagnostics
    out['broker_evidence']=diagnostics(engine)
    out['paper_enabled']=engine.store.get('paper_enabled_v1')=='true'
    from .comparison_runtime import view as comparison_view
    out['comparison_enabled']=engine.store.get('comparison_enabled_v1')=='true'
    out['comparison']=comparison_view(engine,primary)
    from .demo_transport import status as demo_status
    out['demo_preflight']=demo_status(engine,primary)
    out['paper_block']=engine.store.get('paper_block_v1','')
    if primary:
        from .paper_broker import report as paper_report
        out['paper']=paper_report(engine.store,primary['account'],primary['server'])
    from .news_relevance import currencies
    out['classified_news']=[dict(n,currencies=currencies(n)) for n in json.loads(engine.store.get('news_cache','[]'))]
    out['shadow']=report(engine.store,{s:b for s,b in engine.bridges().items() if s!='AUDUSD'},primary,{p['symbol']:p for p in out['pairs'] if p['symbol']!='AUDUSD'},load_settings(),out['market_mode'])
    from .portfolio import position_overview
    out['position_overview']=position_overview(engine.bridges(),state)
    return out


@app.get('/api/trade-history',dependencies=[Depends(auth)])
def trade_history(symbol:str='ALL',closed_offset:int=0,order_offset:int=0,limit:int=100):
    from .trade_history import report,SYMBOLS
    if symbol not in ('ALL',*SYMBOLS) or not 1<=limit<=500 or not 0<=closed_offset<=1000000 or not 0<=order_offset<=1000000:
        raise HTTPException(422,'Invalid history filter')
    return report(engine.store,engine.bridges(),symbol,closed_offset,order_offset,limit)


@app.post('/api/shadow/baseline',dependencies=[Depends(auth)])
def shadow_baseline():
    import json
    with engine.lock:
        primary,pairs=engine.collect()
        if not primary or not all(p['ready'] and not p['positions'] for p in pairs.values()):raise HTTPException(409,'All feeds ready and flat required')
        key='shadow_baseline_v1:'+str(primary['account'])+':'+primary['server']
        if engine.store.get(key) is not None:raise HTTPException(409,'Baseline already initialized')
        engine.store.set(key,json.dumps({'broker_epoch':primary['epoch']}))
        return {'initialized':True}


@app.post('/api/market/closures',dependencies=[Depends(auth)])
def market_closures(body:dict):
    import json,math
    rows=body.get('closures')
    if not isinstance(rows,list) or len(rows)>100:raise HTTPException(422,'Invalid closures')
    for r in rows:
        if not isinstance(r,dict) or set(r)!= {'start','end'} or any(type(r[k]) not in (int,float) or not math.isfinite(r[k]) for k in ('start','end')) or not 0<r['end']-r['start']<=14*86400:raise HTTPException(422,'Invalid UTC closure interval')
    engine.store.set('market_closures_v1',json.dumps(rows))
    return {'count':len(rows)}


@app.get('/api/swap-reference',dependencies=[Depends(auth)])
def swap_reference():
    from .manual_swap import history_view
    with engine.lock:
        try:primary=engine.bridge.snapshot()
        except (ValueError,OSError):primary=None
        return history_view(engine.store,primary)

@app.post('/api/swap-reference',dependencies=[Depends(auth)])
def save_swap_reference(body:dict):
    from .manual_swap import register,KEY,history_view,current,DAILY_BASES
    from .demo_transport import revoke
    import json,time
    with engine.lock:
        policy=json.loads(engine.store.get('demo_arm_v2','{}')).get('ranking_policy')
        if body=={'clear':True}:
            engine.store.set(KEY,'{}')
            if policy=='manual_swap_trial' and engine.store.get('demo_mode_v1')=='auto':revoke(engine)
            return {'reference':None,'execution_enabled':False}
        try:
            primary=engine.bridge.snapshot()
            now=time.time()
            prior=current(engine.store,primary,now)
            value=register(engine.store,primary,body,now)
            if policy=='manual_swap_trial' and engine.store.get('demo_mode_v1')=='auto' and (not prior or prior['basis'] not in DAILY_BASES or value['basis']=='unknown'):revoke(engine)
            return history_view(engine.store,primary)
        except (ValueError,OSError,TypeError,KeyError,ArithmeticError) as ex:raise HTTPException(422,str(ex)) from ex

@app.get('/api/swap-reference/preview',dependencies=[Depends(auth)])
def swap_reference_preview():
    from .manual_swap import preview
    from .market import market_state
    from .config import load_settings
    import time
    with engine.lock:
        primary,pairs=engine.collect()
        now=time.time()
        return preview(engine,primary,pairs,get_state(engine.store),load_settings(),market_state(engine.store,now),now)

@app.get('/api/execution/demo',dependencies=[Depends(auth)])
def demo_preflight():
    from .demo_transport import status
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    return status(engine,primary)

@app.post('/api/execution/demo-auto',dependencies=[Depends(auth)])
def demo_auto_mode(body:dict):
    from .demo_auto import arm
    from .demo_transport import revoke
    from .config import load_settings
    if type(body.get('enabled')) is not bool:raise HTTPException(422,'Boolean required')
    with engine.lock:
        try:
            if not body['enabled']:revoke(engine)
            elif body.get('confirmation')=='RAKUTEN DEMO AUTO':arm(engine,engine.bridge.snapshot(),load_settings())
            elif body.get('confirmation')=='RAKUTEN DEMO PRICE ONLY TRIAL':
                arm(engine,engine.bridge.snapshot(),load_settings(),policy='price_only_trial')
            elif body.get('confirmation')=='RAKUTEN DEMO MANUAL SWAP TRIAL':
                arm(engine,engine.bridge.snapshot(),load_settings(),policy='manual_swap_trial')
            else:raise ValueError('Explicit demo confirmation required')
        except (ValueError,OSError,KeyError,TypeError) as ex:raise HTTPException(409,str(ex)) from ex
    return {'enabled':body['enabled']}

@app.post('/api/execution/demo-review',dependencies=[Depends(auth)])
def demo_review(body:dict):
    from .demo_review import review
    if body.get('confirmation') not in ('PREVIEW CLOSED DEMO','REVIEW CLOSED DEMO'):raise HTTPException(422,'Explicit review required')
    with engine.lock:
        try:return review(engine,engine.bridge.snapshot(),body.get('order_id'),body.get('ticket'),body['confirmation']=='REVIEW CLOSED DEMO')
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError) as ex:raise HTTPException(409,str(ex)) from ex

@app.get('/api/strategy-research',dependencies=[Depends(auth)])
def strategy_research():
    from .strategy_research import report
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    return report(engine.store,primary)

@app.get('/api/nextgen-research',dependencies=[Depends(auth)])
def nextgen_report():
    from .nextgen_research import key_for,report
    try:key=key_for(engine.bridge.snapshot())
    except (ValueError,OSError,TypeError,KeyError):
        return {'status':'demo feed unavailable','execution_enabled':False,'ai_enabled':False,'rules':[],'samples':0}
    return report(home()/'nextgen-research.sqlite3',engine.store.path,key)

@app.post('/api/nextgen-research/ai',dependencies=[Depends(auth)])
def nextgen_ai_mode(body:dict):
    from .nextgen_research import key_for,connect,set_state
    if type(body.get('enabled')) is not bool or body.get('confirmation')!='NEXTGEN RESEARCH ONLY':
        raise HTTPException(422,'Explicit research-only confirmation required')
    try:key=key_for(engine.bridge.snapshot())
    except (ValueError,OSError,TypeError,KeyError):raise HTTPException(409,'Fresh Rakuten demo feed required')
    with connect(home()/'nextgen-research.sqlite3') as db:
        db.execute('BEGIN IMMEDIATE')
        set_state(db,key,'ai_enabled',body['enabled'])
        set_state(db,key,'ai_status','waiting' if body['enabled'] else 'disabled')
    return {'enabled':body['enabled'],'execution_enabled':False}

@app.get('/api/strategy-history',dependencies=[Depends(auth)])
def strategy_history(days:int=7):
    from .strategy_history import report,DAYS
    if days not in DAYS:raise HTTPException(422,'Unsupported history range')
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    return report(engine.store,primary,days)

@app.get('/api/ai-quality',dependencies=[Depends(auth)])
def ai_quality_report():
    from .ai_quality import report
    from .config import load_settings
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    return report(engine.store,primary,load_settings())

@app.post('/api/ai-quality/macro',dependencies=[Depends(auth)])
def ai_quality_macro(body:dict):
    from .ai_quality import register_macro
    with engine.lock:
        try:return register_macro(engine.store,body)
        except (ValueError,TypeError,KeyError,ArithmeticError,AttributeError) as ex:raise HTTPException(422,str(ex)) from ex

@app.post('/api/ai-quality/review',dependencies=[Depends(auth)])
def ai_quality_review(body:dict):
    from .ai_quality_review import review
    from .config import load_settings
    if body.get('confirmation')!='AI QUALITY RESEARCH ONLY':raise HTTPException(422,'Explicit research confirmation required')
    with engine.lock:
        try:return review(engine.store,engine.bridge.snapshot(),load_settings(),body.get('symbol'))
        except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,OSError) as ex:raise HTTPException(422,str(ex)) from ex

@app.post('/api/strategy-research/external',dependencies=[Depends(auth)])
def strategy_external(body:dict):
    from .strategy_external import register
    with engine.lock:
        try:return register(engine.store,body)
        except (ValueError,KeyError,TypeError,ArithmeticError) as ex:raise HTTPException(422,str(ex)) from ex

@app.post('/api/strategy-research/mode',dependencies=[Depends(auth)])
def strategy_research_mode(body:dict):
    if type(body.get('enabled')) is not bool or body.get('confirmation')!='STRATEGY RESEARCH PAPER ONLY':raise HTTPException(422,'Explicit paper-only confirmation required')
    with engine.lock:engine.store.set('strategy_research_enabled_v1','true' if body['enabled'] else 'false')
    return {'enabled':body['enabled'],'execution_enabled':False}

@app.get('/api/settlement-evidence',dependencies=[Depends(auth)])
def settlement_evidence():
    from .demo_settlement_capture import status
    try:primary=engine.bridge.snapshot()
    except (OSError,ValueError):primary=None
    if primary is None:return {'samples':0,'last_status':'PRIMARY_UNAVAILABLE','settlement_verified':False,'production_approved':False}
    return status(engine.store,primary)

@app.post('/api/execution/stop-all',dependencies=[Depends(auth)])
def stop_all():
    from .demo_transport import stop
    with engine.lock:
        stop(engine)
        engine.store.set('strategy_research_enabled_v1','false')
    return {'execution_enabled':False,'paper_entries':False,'comparison_entries':False}

@app.post('/api/execution/comparison-mode',dependencies=[Depends(auth)])
def comparison_mode(body:dict):
    if type(body.get('enabled')) is not bool or body.get('confirmation')!='COMPARISON PAPER ONLY':raise HTTPException(422,'Explicit comparison confirmation required')
    with engine.lock:
        engine.store.set('comparison_enabled_v1','true' if body['enabled'] else 'false')
    return {'enabled':body['enabled'],'execution_enabled':False}

@app.post('/api/execution/paper-mode',dependencies=[Depends(auth)])
def paper_mode(body:dict):
    if type(body.get('enabled')) is not bool or body.get('confirmation')!='PAPER ONLY':raise HTTPException(422,'Explicit paper-only confirmation required')
    with engine.lock:
        engine.store.set('paper_enabled_v1','true' if body['enabled'] else 'false')
    return {'enabled':body['enabled'],'execution_enabled':False}

@app.get('/api/execution/paper',dependencies=[Depends(auth)])
def execution_paper():
    from .paper_broker import report
    try:primary=engine.bridge.snapshot()
    except (ValueError,OSError):primary=None
    if not primary or primary.get('age_seconds',999)>35:
        return {'mode':'paper_only','execution_enabled':False,'blocked':'Fresh account identity required'}
    return report(engine.store,primary['account'],primary['server'])

@app.get('/api/execution/rehearsal',dependencies=[Depends(auth)])
def execution_rehearsal():
    from .execution_journal import report
    return report(engine.store)

@app.get('/api/resources',dependencies=[Depends(auth)])
def resource_history():
    import json,time
    with engine.store.connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS resource_samples(at REAL PRIMARY KEY,data TEXT NOT NULL)')
        rows=[json.loads(r[0]) for r in db.execute('SELECT data FROM resource_samples WHERE at>=? ORDER BY at',(time.time()-86400,))]
    from .day13_monitor import traffic
    with engine.store.connect() as db:
        history=[json.loads(r[0]) for r in db.execute('SELECT data FROM resource_samples WHERE at>=? ORDER BY at',(time.time()-32*86400,))]
    from .config import home
    etw={'status':'not measured'}
    try:
        path=home()/'network-etw-summary.json'
        if path.stat().st_size<=1000000:
            report=json.loads(path.read_text(encoding='utf-8-sig'))
            etw={k:report.get(k) for k in ('status','scope','start','end','events','unmapped','groups')}
    except (OSError,ValueError,TypeError):pass
    return {'samples':rows,'traffic':traffic(history,time.time()),'etw':etw}


@app.get('/api/research',dependencies=[Depends(auth)])
def research(days:int=1,symbol:str='USDJPY'):
    from .monitor import metrics,indicator_series,carry,states
    from .bridge import CHART_FRAMES
    from .presentation import budget_view,next_fundamental,swap_view,JST
    from .config import load_settings
    from datetime import datetime
    import json,time
    state=get_state(engine.store)
    pair_state=state.get('pairs',{}).get(symbol,{})
    if symbol not in engine.bridges():raise HTTPException(422,'Invalid symbol')
    chart_bridge=engine.bridges()[symbol]
    if days not in (0,1,7,30,90):raise HTTPException(422,'Invalid range')
    from .pair_history import same_account,view
    try:s=engine.bridge.snapshot()
    except (ValueError,OSError):s=None
    try:q=chart_bridge.snapshot()
    except (ValueError,OSError):q=None
    ready=same_account(q,s,symbol)
    if not s or state.get('account')!=s['account'] or state.get('server')!=s['server']:state={};pair_state={}
    charts={}
    for tf in CHART_FRAMES:
        try:
            path=chart_bridge.path/f'bars_{tf}.csv'
            # Long frames are optional display-only data; do not reuse a stale export.
            available=ready and (tf not in ('W1','MN1') or (path.exists() and 0<=time.time()-path.stat().st_mtime<=180))
            bars=chart_bridge.bars(tf) if available else []
            m=metrics(bars) if len(bars)>=65 else None
            charts[tf]={'bars':bars,'metrics':m,'series':indicator_series(bars),'states':states(m) if m else {}}
        except (ValueError,OSError):charts[tf]={'bars':[],'metrics':None,'series':[],'states':{}}
    try:positions=chart_bridge.positions() if ready else None
    except (ValueError,OSError):positions=None
    now=datetime.now(JST)
    settings=load_settings()
    offset=chart_bridge.clock_offset(s['account']) if ready else None
    data=view(engine.store,s,symbol,days)
    from .broker_evidence import audusd_carry
    cv=audusd_carry(q,s) if symbol=='AUDUSD' else carry(q)
    from .official_swap import cached,decorate
    audit=decorate(dict(symbol=symbol,quote=q if ready else None,carry=cv),cached(engine.store),s)
    cv=audit['carry']
    return {'symbol':symbol,'feed_ready':ready,'pair_quote':{k:q[k] for k in ('bid','ask','spread_pips')} if ready else None,'clock_offset':offset,
        'budget_view':budget_view(engine.store.daily_spend(now.strftime('%Y-%m')),now),
        'budget_breakdown':engine.store.budget_breakdown(now.strftime('%Y-%m'),settings.monthly_api_budget_jpy),
        'next_fundamental':next_fundamental(time.time()),
        'fundamental_monitor':dict({k:v for k,v in state.items() if k not in ('seen','pairs')},last_review_reasons=pair_state.get('review_reasons',[])),
        'official_swap':audit['official_swap'],'swap_view':swap_view(cv,settings.swing_days) if ready else {'verified':False,'reason':'通貨ペア未接続・相場情報古い'},
        'pending_triggers':pair_state.get('pending',[]),'last_triggers':pair_state.get('last_triggers',[]),
        'charts':charts,'samples':engine.store.sample_range(s['account'],days) if s else [],
        'portfolio_floating':engine.store.portfolio_floating_range(s['account'],s['server'],days) if s and s.get('demo')==1 and s.get('server')=='RakutenSecurities-Demo' else {'samples':[],'complete_count':0,'incomplete_count':0,'expected_pairs':4},
        'portfolio_realized':engine.store.portfolio_realized(s['account'],s['server']) if s and s.get('demo')==1 and s.get('server')=='RakutenSecurities-Demo' else {'samples':[],'history_at':{},'trade_count':0,'status':'account_unavailable'},
        'pair_samples':data['samples'],'pair_performance':data['performance'],'pair_trades':data['trades'],'history_at':data.get('history_at'),
        'decisions':engine.store.decisions(1000),'decision_timeline':engine.store.decision_timeline(s['account'] if s and s.get('demo')==1 and s.get('server')=='RakutenSecurities-Demo' else None,symbol),'realized':data['realized'],'markers':data['trades'],
        'positions':positions,'adjustments':engine.store.adjustments(s['account']) if s else []}


class Manual(BaseModel):
    kind:str
    ticket:int=0
    confirmation:str=Field(max_length=80)


class Analyze(BaseModel):
    kind:str
    symbol:str='USDJPY'


@app.post('/api/manual',dependencies=[Depends(auth)])
def manual(cmd:Manual):
    try:return {'command_id':engine.manual(cmd.kind,cmd.ticket,cmd.confirmation)}
    except (ValueError,RuntimeError) as exc:raise HTTPException(409,str(exc)) from exc


@app.post('/api/analyze',dependencies=[Depends(auth)])
def analyze_now(cmd:Analyze):
    try:return engine.run_analysis(cmd.kind,place_order=False,symbol=cmd.symbol)
    except (ValueError,RuntimeError) as exc:raise HTTPException(409,str(exc)) from exc


@app.post('/api/settings',dependencies=[Depends(auth)])
def settings(patch:dict):
    try:return engine.update_settings(patch).model_dump()
    except ValueError as exc:raise HTTPException(422,str(exc)) from exc


@app.post('/api/resolve',dependencies=[Depends(auth)])
def resolve(body:dict):
    # Never assume a missing ACK means the trade did not execute.
    if body.get('confirmation')!='I VERIFIED MT4 HISTORY':raise HTTPException(400,'Verify MT4 orders/history first')
    with engine.lock:
        pending=engine.store.pending()
        if not pending:raise HTTPException(404,'No pending command')
        engine.store.finish_command(pending['id'],'Operator reconciled order in MT4',False)
        engine.store.event('WARN','command',f"Operator manually resolved {pending['id']} after MT4 history verification")
        return {'resolved':pending['id']}



@app.get("/api/ai-multiprovider",dependencies=[Depends(auth)])
def ai_multiprovider_report():
    from .ai_multiprovider import report
    return report(home()/"ai-multiprovider.sqlite3")

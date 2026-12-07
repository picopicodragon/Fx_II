import math,time,json
from types import SimpleNamespace
import pytest
from fxii import strategy_research as r
from fxii.config import Settings
from fxii.execution_plan import Contract,Limits,research_plan

def test_neutral_separate_from_position():
    assert r.direction('HOLD')=='UNKNOWN'
    assert r.direction('KEEP')=='UNKNOWN'
    assert r.direction('CLOSE')=='UNKNOWN'

def test_lead_holdout_and_missing():
    import random
    rng=random.Random(123)
    x=[rng.uniform(-.002,.002) for _ in range(240)]
    a={0:100.};b={0:100.}
    for i in range(1,len(x)):
        a[i*3600]=a[(i-1)*3600]*math.exp(x[i])
        b[i*3600]=b[(i-1)*3600]*math.exp(x[i-1]*.7)
    out=r.forecast('T',{'T':b,'X':a},1)
    assert out['usable'] and out['predictor']=='X' and out['holdout_hit']>.95
    assert out['predicted_bp']==pytest.approx(x[-1]*.7*10000)
    assert not r.forecast('T',{'T':b,'X':a},168)['usable']
    assert not r.forecast('T',{'T':b,'X':dict(list(a.items())[:-1])},1)['usable']
    # A forecast is independent of unavailable subsequent labels.
    assert out['bar']==max(b)

def test_regime_and_risk():
    p={'frames':{'H1':dict(atr=.03,atr_ratio=1,adx=15,ema20=150,ema50=150,close=149.98,rsi=30,bb_lower=149.99,bb_upper=150.05,bb_middle=150.02),
                 'H4':dict(atr_ratio=1,adx=15,ema20=150,ema50=150),
                 'M15':dict(change_pct=.01,macd=.02,macd_signal=.01)}}
    ctx={'fundamental':dict(direction='NEUTRAL',assessment='sufficient',confidence=.8),'technical':dict(direction='NEUTRAL',assessment='sufficient',confidence=.8,leverage=0)}
    assert r.hypothesis('D_CARRY','BUY',p,ctx,None)<0
    assert r.hypothesis('C_REVERSAL','BUY',p,ctx,None)>0
    with pytest.raises(ValueError):r.hypothesis('A_TREND','BUY',p,ctx,None)
    p['frames']['H4'].update(adx=35,ema20=149,ema50=150)
    with pytest.raises(ValueError,match='Strong adverse'):r.hypothesis('C_REVERSAL','BUY',p,ctx,None)
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    l=Limits(150000,150000,150000,150000,150000,leverage_cap=3,risk_cap=.015)
    out=research_plan(c,l,'BUY',.05,2,'open')
    assert not out['execution_enabled'] and out['planned_loss_jpy']<=2250
    with pytest.raises(ValueError):research_plan(c,l,'BUY',.05,1,'weekend')

def test_manual_carry_unknown_and_hypothesis(system):
    from fxii import manual_swap as m
    store,b,_=system;q=b.snapshot();now=time.time()
    p={'quote':{'contract_size':100000}}
    assert not r.ai_carry(store,q,'USDJPY',p,now)['verified']
    ref=dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='135',sell='-140') if s!='AUDUSD' else dict(buy='0.01',sell='-0.31') for s in r.SYMBOLS})
    m.register(store,q,ref,now)
    x=r.ai_carry(store,q,'USDJPY',p,now)
    assert x['source']=='operator_reference' and x['buy_per_10000_day']==135 and not x['settlement_verified']
    assert not r.ai_carry(store,q,'USDJPY',p,now+172800)['verified']

def test_six_books_no_dispatch(system,monkeypatch):
    from fxii import demo_transport,manual_swap as m
    store,b,_=system;q=b.snapshot();now=time.time()
    e=SimpleNamespace(store=store,bridge=b)
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Order from research'))
    monkeypatch.setattr(r,'feeds',lambda *a:({},{}))
    monkeypatch.setattr(r,'evidence',lambda *a:({},{}) )
    store.set('strategy_research_enabled_v1','true')
    r.tick(e,q,{}, {},Settings(),'open',now)
    out=r.report(store,q)
    assert not out['execution_enabled'] and len(out['books'])==6
    assert len(out['latest']['candidates'])==48 and all(not x['eligible'] for x in out['latest']['candidates'])
    assert not (b.path/'command.csv').exists()
    assert r.report(store,dict(q,account=q['account']+1))['books']==[]
    store.set('strategy_research_enabled_v1','false')
    r.tick(e,q,{}, {},Settings(),'weekend',now+61)
    assert not r.report(store,q)['enabled']

def test_forecast_outcome(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server'])
    with store.connect() as db:
        db.execute('INSERT INTO strategy_forecasts(account,server,symbol,bar,horizon,issued,base_price,predicted,detail) VALUES(?,?,?,?,?,?,?,?,?)',(*key,'USDJPY',3600,1,3600,100,10,'{}'))
        r.settle_forecasts(db,key,{'USDJPY':{3600:100,7200:101}},8000)
    f=next(x for x in r.report(store,q)['forecasts'] if x['symbol']=='USDJPY' and x['horizon']==1)
    assert f['count']==1 and f['hit_pct']==100 and f['mae_bp']==pytest.approx(math.log(1.01)*10000-10)

def test_external_permissions_and_no_backdating(system):
    from fxii import strategy_external as x
    store,b,_=system
    now=1796086800
    from datetime import datetime,timezone
    t=now//3600*3600
    body=dict(series='VIX',source='permitted provider',value=20.,close_utc=datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:00:00Z'),permission_confirmed=True)
    with pytest.raises(ValueError):x.register(store,dict(body,permission_confirmed=False),t+1)
    with pytest.raises(ValueError):x.register(store,body,t+301)
    assert not x.register(store,body,t+1)['execution_enabled']
    with pytest.raises(ValueError):x.register(store,dict(body,value=21),t+2)
    with pytest.raises(ValueError):x.register(store,dict(body,source='other'),t+2)
    q=b.snapshot();key=(q['account'],q['server'])
    with store.connect() as db:
        x.cycle(db,key,{'USDJPY':(t,t+3600,150)},t+2,r.forecast)
        assert x.summary(db,key)['aligned']==1
        assert x.summary(db,key)['evaluated']==0

@pytest.mark.parametrize('opposing_cot',[False,True])
def test_paper_trade_and_protection_when_stopped(system,monkeypatch,opposing_cot):
    from fxii import demo_transport,manual_swap as m
    store,b,_=system;q=b.snapshot();now=time.time()
    e=SimpleNamespace(store=store,bridge=b)
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Order from research'))
    c=Contract('USDJPY',150,150.015,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    state={'account':q['account'],'server':q['server']}
    frames={'H1':dict(t=3600,atr=.03,atr_ratio=1,adx=15,ema20=150,ema50=150,close=150.0075,rsi=50,bb_lower=149.9,bb_upper=150.1,bb_middle=150.0),'H4':dict(atr_ratio=1,adx=15,ema20=150,ema50=150),'M15':dict(change_pct=0,macd=0,macd_signal=0)}
    pairs={'USDJPY':dict(ready=True,frames=frames,positions=[])}
    monkeypatch.setattr(r,'feeds',lambda *a:({'USDJPY':c},{'USDJPY':c}))
    monkeypatch.setattr(r,'evidence',lambda *a:({'USDJPY':{3600:150}}, {'USDJPY':(int(now//3600)*3600,3600,150)}))
    ctx={'fundamental':dict(direction='NEUTRAL',assessment='sufficient',confidence=.8),'technical':dict(direction='NEUTRAL',assessment='sufficient',confidence=.8,leverage=0)}
    monkeypatch.setattr(r,'ai_context',lambda *a:ctx)
    ref=dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='135',sell='-140') if s!='AUDUSD' else dict(buy='0.01',sell='-0.31') for s in r.SYMBOLS})
    m.register(store,q,ref,now)
    store.set('strategy_research_enabled_v1','true')
    if opposing_cot:
        monkeypatch.setattr(r.participation,'observations',lambda _: {'JPY':{'COT':dict(fresh=True,day='same',net_share=.4)}})
    r.tick(e,q,pairs,state,Settings(),'open',now)
    if opposing_cot:
        report=r.report(store,q)
        candidates=report['latest']['candidates']+report['latest']['shadow_candidates']
        assert len(candidates)==96 and all('participation' in c for c in candidates)
        buy=next(c for c in candidates if (c['strategy'],c['symbol'],c['side'])==('D_CARRY','USDJPY','BUY'))
        assert buy['participation']['base_eligible'] and not buy['eligible']
        assert buy['participation']['checks']['aligned'] is False
        assert not next(b for b in report['books'] if b['strategy']=='D_CARRY')['open']
        return
    book=next(x for x in r.report(store,q)['books'] if x['strategy']=='D_CARRY')
    assert book['open']==1 and book['closed']==0
    with store.connect() as db:
        trade=db.execute("SELECT * FROM strategy_trades WHERE strategy='D_CARRY'").fetchone()
        assert trade['lots']==.01 and trade['daily_swap']==13
        assert db.execute('SELECT COUNT(*) FROM strategy_exit_trials WHERE trade_id=?',(trade['id'],)).fetchone()[0]==11
    store.set('strategy_research_enabled_v1','false')
    from dataclasses import replace
    c=replace(c,bid=trade['sl']-.001,ask=trade['sl']+.014)
    r.tick(e,q,pairs,state,Settings(),'open',now+5)
    book=next(x for x in r.report(store,q)['books'] if x['strategy']=='D_CARRY')
    assert book['open']==0 and book['closed']==1 and book['price_pnl']<0
    assert book['hypothetical_swap']==0
    assert r.report(store,q)['exit_research']['complete_cohorts']==1
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_independent_context_with_position(system):
    from fxii.ai import analyze,checked_market_context
    store,_,_=system
    class Model:
        responses=None
        def __init__(self):self.responses=self
        def create(self,**kw):
            schema=kw['text']['format']['schema']
            assert schema['properties']['signal']['enum']==['KEEP','CLOSE','HOLD']
            assert 'market_direction' in schema['required']
            v=dict(signal='KEEP',confidence=.8,reason='test',risk_flags=[],suggested_leverage=0,market_direction='SELL',market_assessment='sufficient')
            return SimpleNamespace(status='completed',output_text=json.dumps(v),usage=SimpleNamespace(input_tokens=100,output_tokens=50))
    result=analyze(store,Settings(),'technical',dict(mode='observation_only',positions=[dict(ticket=1,side='BUY')]),150,Model())
    assert result['signal']=='KEEP' and result['market_direction']=='SELL'
    with pytest.raises(ValueError):checked_market_context(dict(market_direction='NEUTRAL',market_assessment='insufficient'))

def test_uncertain_hold_not_a_range():
    p={'frames':{'H1':dict(atr=.03,atr_ratio=1,adx=15,ema20=150,ema50=150),'H4':dict(atr_ratio=1,adx=15,ema20=150,ema50=150),'M15':{}}}
    ctx={'fundamental':dict(signal='HOLD',direction='UNKNOWN',assessment='insufficient',confidence=.8),'technical':dict(signal='HOLD',direction='NEUTRAL',assessment='sufficient',confidence=.8)}
    with pytest.raises(ValueError,match='AI context insufficient'):r.hypothesis('D_CARRY','BUY',p,ctx,None)

def test_advisory_requires_matched_evidence():
    now=time.time()
    b=[dict(strategy=s,capital=150000,started=now-21*86400,closed=30,price_pnl=100,hypothetical_swap=0,max_dd=2) for s in r.STRATEGIES]
    assert r.advisory(b[:-1],now)['strategy'] is None
    b[1]['closed']=29
    assert r.advisory(b,now)['strategy'] is None
    b[1].update(closed=30,price_pnl=1000)
    result=r.advisory(b,now)
    assert result['strategy']=='B_LEAD' and not result['execution_enabled']
    b[1]['price_pnl']=-1000
    assert r.advisory(b,now)['strategy']!='B_LEAD'

def test_authenticated_research_routes(system,monkeypatch):
    from fastapi.testclient import TestClient
    from fxii import webapp,demo_transport
    from fxii.multi_engine import MultiEngine
    store,b,_=system
    monkeypatch.setattr(webapp,'engine',MultiEngine(store,b))
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Research API dispatched'))
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    assert client.get('/api/strategy-research').status_code==401
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    url='/api/strategy-research/mode'
    assert client.post(url,headers=headers,json=dict(enabled=True,confirmation='bad')).status_code==422
    assert client.post(url,headers=headers,json=dict(enabled=True,confirmation='STRATEGY RESEARCH PAPER ONLY')).json()['enabled']
    assert not client.get('/api/strategy-research',headers=headers).json()['execution_enabled']
    assert client.post('/api/strategy-research/external',headers=headers,json={}).status_code==422
    assert client.post('/api/execution/stop-all',headers=headers,json={}).status_code==200
    assert not client.get('/api/strategy-research',headers=headers).json()['enabled']
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_local_provider_file_requires_optin(system,monkeypatch,tmp_path):
    from fxii import strategy_external as x
    from datetime import datetime,timezone
    store,_,_=system;t=1796086800//3600*3600
    f=tmp_path/'index.json'
    f.write_text(json.dumps([dict(series='DXY',source='permitted provider',value=100,close_utc=datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%dT%H:00:00Z'),permission_confirmed=True)]))
    monkeypatch.setenv('FXII_EXTERNAL_INDEX_FILE',str(f));monkeypatch.delenv('FXII_EXTERNAL_INDEX_PERMISSION',raising=False)
    assert x.ingest_local(store,t+10)['status']=='disabled'
    monkeypatch.setenv('FXII_EXTERNAL_INDEX_PERMISSION','1')
    assert x.ingest_local(store,t+10)['accepted']==1
    assert x.ingest_local(store,t+301)['rejected']==1
    with store.connect() as db:assert db.execute('SELECT COUNT(*) FROM strategy_external').fetchone()[0]==1

def test_lead_and_reversal_candidate_with_neutral_context(system):
    from fxii import manual_swap as m
    store,b,_=system;q=b.snapshot();now=time.time()
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    l=Limits(150000,150000,150000,150000,150000,leverage_cap=3,risk_cap=.015)
    p={'frames':{'H1':dict(t=3600,atr=.03,atr_ratio=1,adx=15,ema20=150,ema50=150,close=150.0025,rsi=30,bb_lower=150.003,bb_upper=150.08,bb_middle=150.06),'H4':dict(atr_ratio=1,adx=15,ema20=150,ema50=150),'M15':dict(change_pct=.01,macd=.02,macd_signal=.01)}}
    ctx={k:dict(direction='NEUTRAL',assessment='sufficient',confidence=.8,signal='HOLD',leverage=0) for k in ('fundamental','technical')}
    ref=dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='135',sell='-140') if s!='AUDUSD' else dict(buy='0.01',sell='-0.31') for s in r.SYMBOLS})
    model=dict(usable=True,predicted_bp=20,close_utc=now,horizon=1)
    a=r.evaluate('B_LEAD','USDJPY','BUY',p,c,ctx,model,ref,q,Settings(),l,now)
    z=r.evaluate('C_REVERSAL','USDJPY','BUY',p,c,ctx,None,ref,q,Settings(),l,now)
    assert a['eligible'] and a['swap_jpy']==0
    assert z['eligible'] and z['net_jpy']>0
    assert not r.evaluate('A_TREND','USDJPY','BUY',p,c,ctx,None,ref,q,Settings(),l,now)['eligible']

def test_deployment_embedded_python_compiles():
    import re
    from pathlib import Path
    script=(Path(__file__).resolve().parents[1]/'scripts'/'deploy-strategy-research.ps1').read_text(encoding='utf-8')
    snippets=re.findall(r"\$(\w+)\s*=\s*@'\n(.*?)\n'@",script,re.S)
    # All three embedded Python scripts must compile, including the backup
    # before changing the unresolved order's review state.
    assert [name for name,_ in snippets]==['probe','backupReview','backupCode']
    assert len(re.findall(r"@'\n(.*?)\n'@",script,re.S))==len(snippets)
    for name,code in snippets:compile(code,'deployment_'+name,'exec')

import math,time
from copy import deepcopy
from types import SimpleNamespace
import pytest
from fxii import pullback_strategy as p,strategy_research as r
from fxii.config import Settings
from fxii.execution_plan import Contract,Limits

def setup(side='BUY'):
    sign=1 if side=='BUY' else -1
    def price(d):return 150+sign*d
    h=dict(t=3600,atr=.2,atr_ratio=1,adx=18,ema20=price(.1),ema50=150,close=150,rsi=38 if sign>0 else 62,bb_lower=149.98,bb_upper=150.4,bb_middle=150.25)
    if sign<0:h.update(bb_lower=149.6,bb_upper=150.02,bb_middle=149.75)
    m=dict(t=0,adx=25,atr_ratio=1,ema20=price(.5),ema50=150)
    d=dict(t=0,ema20=price(.8),ema50=150)
    fast=dict(t=3600,macd=-sign*.01,macd_signal=0,change_pct=.01*sign)
    frames=dict(H1=h,H4=m,D1=d,M15=fast)
    prior=deepcopy(frames)
    prior['H1']['rsi']=34 if sign>0 else 66
    prior['H4']['ema20']=price(.4);prior['D1']['ema20']=price(.7)
    prior['M15']['macd']=-sign*.02
    ctx={k:dict(direction='NEUTRAL',assessment='sufficient',confidence=.8,risk_flags=[]) for k in ('fundamental','technical')}
    return dict(frames=frames,pullback_prior=prior),ctx

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_early_before_crossover(side):
    pair,ctx=setup(side);sign=1 if side=='BUY' else -1
    x=p.signal(side,pair['frames'],pair['pullback_prior'])
    assert x['move']*sign>0 and not x['model_support']
    assert r.hypothesis('F_PULLBACK',side,pair,ctx,None)==x['move']
    assert p.signal(side,pair['frames'],pair['pullback_prior'],dict(usable=True,predicted_bp=sign))['model_support']
    assert not p.signal(side,pair['frames'],pair['pullback_prior'],dict(usable=False,predicted_bp=-sign))['model_support']
    with pytest.raises(ValueError,match='opposes'):p.signal(side,pair['frames'],pair['pullback_prior'],dict(usable=True,predicted_bp=-sign))

@pytest.mark.parametrize('change,reason',[
    (lambda x:x['frames']['D1'].update(ema20=149),'higher trend'),
    (lambda x:x['frames']['H4'].update(adx=15),'higher trend'),
    (lambda x:x['frames']['H1'].update(rsi=52),'location'),
    (lambda x:x['frames']['M15'].update(macd=.01),'pre-crossover'),
    (lambda x:x['frames']['M15'].update(macd=-.03),'pre-crossover'),
    (lambda x:x['frames']['H1'].update(atr_ratio=1.6),'High volatility'),
    (lambda x:x['pullback_prior'].pop('M15'),'evidence')
])
def test_reject_bad_setup(change,reason):
    pair,ctx=setup();change(pair)
    with pytest.raises(ValueError,match=reason):r.hypothesis('F_PULLBACK','BUY',pair,ctx,None)

def test_context_and_scenario(system):
    from fxii import manual_swap as m
    store,b,_=system;primary=b.snapshot();now=time.time()
    pair,ctx=setup()
    ref=dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='1',sell='-1') for s in r.SYMBOLS})
    m.register(store,primary,ref,now);ref=m.current(store,primary,now)
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    l=Limits(150000,150000,150000,150000,150000,risk_cap=.015)
    args=(ref,primary,Settings(),l,now)
    x=r.evaluate('F_PULLBACK','USDJPY','BUY',pair,c,ctx,None,*args)
    assert x['eligible'],x
    assert x['hours']==24 and x['policy']==p.POLICY and x['stress_jpy']>0 and not x['plan']['execution_enabled']
    bad=deepcopy(ctx);bad['technical']['risk_flags']=['unknown_material_risk']
    assert not r.evaluate('F_PULLBACK','USDJPY','BUY',pair,c,bad,None,*args)['eligible']
    bad=deepcopy(ctx);bad['technical']['direction']='SELL'
    assert not r.evaluate('F_PULLBACK','USDJPY','BUY',pair,c,bad,None,*args)['eligible']
    from dataclasses import replace
    assert not r.evaluate('F_PULLBACK','USDJPY','BUY',pair,replace(c,bid=150.1,ask=150.105),ctx,None,*args)['eligible']

def test_timing_actual_entries(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=200000.
    with store.connect() as db:
        for strategy,symbol,side,bar,opened,entry in [('F_PULLBACK','USDJPY','BUY',1,now-90000,149.7),('F_PULLBACK','USDJPY','BUY',2,now-600,150),('A_TREND','USDJPY','BUY',3,now-300,150.1),('F_PULLBACK','AUDUSD','SELL',4,now-10,.66)]:
            cur=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail,closed,pnl,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,strategy,symbol,side,bar,opened,opened+86400,entry,.01,100000,entry*.99,entry*1.01,0,'{"exit_policy":"target_trailing_v1"}',opened+1,-10,'SL'))
        x=p.timing_report(db,key,now)
        assert x['entries']==3 and x['matched']==1 and x['unmatched_24h']==1 and x['pending']==1
        assert x['mean_entry_improvement_pips']==pytest.approx(10) and x['mean_lead_minutes']==5
        assert x['closed_before_a']==1 and x['stop_exit_pct']==100
        assert p.timing_report(db,(key[0]+1,key[1]),now)['entries']==0


def test_evidence_rejects_stale_future_and_mismatched_closed_bars():
    from fxii.monitor import metrics
    now=1800000000.;offset=7200;epoch=int(now)+offset
    quote=dict(account=123,server='RakutenSecurities-Demo',symbol='USDJPY',demo=1,age_seconds=1,quote_age_seconds=2,epoch=epoch)
    bars={}
    for tf,seconds in (('M15',900),('H1',3600),('H4',14400),('D1',86400)):
        last=epoch//seconds*seconds-seconds
        bars[tf]=[dict(t=last-(79-i)*seconds,o=150+i*.001,h=150+i*.001+.01,l=150+i*.001-.01,c=150+i*.001) for i in range(80)]
    bridge=SimpleNamespace(snapshot=lambda:quote,clock_offset=lambda account:offset,bars=lambda tf:bars[tf])
    engine=SimpleNamespace(bridges=lambda:{'USDJPY':bridge})
    pairs={'USDJPY':dict(ready=True,frames={tf:metrics(v) for tf,v in bars.items()})}
    out=p.evidence(engine,quote,pairs,now)
    assert out['USDJPY']['M15']['t']==bars['M15'][-2]['t']
    quote['quote_age_seconds']=121
    assert not p.evidence(engine,quote,pairs,now)
    quote['quote_age_seconds']=2
    pairs['USDJPY']['frames']['M15']['t']+=900
    assert not p.evidence(engine,quote,pairs,now)
    pairs['USDJPY']['frames']['M15']['t']-=900
    bars['M15'][-2]['t']-=900
    assert not p.evidence(engine,quote,pairs,now)

def test_f_tick_registers_six_variants_without_broker_dispatch(system,monkeypatch):
    from fxii import manual_swap as m,demo_transport
    from dataclasses import replace
    store,b,_=system;primary=b.snapshot();now=time.time()
    pair,ctx=setup()
    pair.update(ready=True,positions=[])
    pairs={'USDJPY':pair}
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    engine=SimpleNamespace(store=store,bridge=b)
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**kw:pytest.fail('paper dispatched'))
    monkeypatch.setattr(r,'feeds',lambda *a:({'USDJPY':c},{'USDJPY':c}))
    monkeypatch.setattr(r,'evidence',lambda *a:({'USDJPY':{3600:150}}, {'USDJPY':(int(now//3600)*3600,3600,150)}))
    monkeypatch.setattr(p,'evidence',lambda *a:{'USDJPY':pair['pullback_prior']})
    monkeypatch.setattr(r,'ai_context',lambda *a:ctx)
    ref=dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='1',sell='-1') for s in r.SYMBOLS})
    m.register(store,primary,ref,now)
    store.set('strategy_research_enabled_v1','true')
    state=dict(account=primary['account'],server=primary['server'])
    r.tick(engine,primary,pairs,state,Settings(),'open',now)
    out=r.report(store,primary)
    assert len(out['books'])==6 and len(out['latest']['candidates'])==48
    with store.connect() as db:
        trade=db.execute("SELECT * FROM strategy_trades WHERE strategy='F_PULLBACK'").fetchone()
        assert trade and trade['bar']==pair['frames']['M15']['t']
        assert db.execute('SELECT COUNT(*) FROM strategy_exit_trials WHERE trade_id=?',(trade['id'],)).fetchone()[0]==11
    assert not next(x for x in out['books'] if x['strategy']=='F_PULLBACK')['mixed_policy']
    store.set('strategy_research_enabled_v1','false')
    c=replace(c,bid=trade['tp']+.01,ask=trade['tp']+.015)
    r.tick(engine,primary,pairs,state,Settings(),'open',now+5)
    out=r.report(store,primary)
    assert next(x for x in out['books'] if x['strategy']=='F_PULLBACK')['open']==1
    assert next(x for x in out['exit_research']['active'] if x['variant']=='TR-20')['armed']==1
    assert not (b.path/'demo_v040'/'command.csv').exists()


@pytest.mark.parametrize('missing',['snapshot','clock_offset','bars'])
def test_incomplete_bridge_only_excludes_affected_pair(missing):
    from fxii.monitor import metrics
    now=1800000000.;offset=7200;epoch=int(now)+offset
    quote=dict(account=123,server='RakutenSecurities-Demo',symbol='AUDJPY',demo=1,age_seconds=1,quote_age_seconds=2,epoch=epoch)
    bars={}
    for tf,seconds in (('M15',900),('H1',3600),('H4',14400),('D1',86400)):
        last=epoch//seconds*seconds-seconds
        bars[tf]=[dict(t=last-(79-i)*seconds,o=150+i*.001,h=150+i*.001+.01,l=150+i*.001-.01,c=150+i*.001) for i in range(80)]
    good=SimpleNamespace(snapshot=lambda:quote,clock_offset=lambda account:offset,bars=lambda tf:bars[tf])
    bad=SimpleNamespace(snapshot=lambda:dict(quote,symbol='USDJPY'),clock_offset=lambda account:offset,bars=lambda tf:bars[tf])
    delattr(bad,missing)
    engine=SimpleNamespace(bridges=lambda:{'USDJPY':bad,'AUDJPY':good})
    frames={tf:metrics(v) for tf,v in bars.items()}
    pairs={s:dict(ready=True,frames=frames) for s in ('USDJPY','AUDJPY')}
    assert set(p.evidence(engine,quote,pairs,now))=={'AUDJPY'}

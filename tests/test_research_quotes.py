import json,time
from types import SimpleNamespace
import pytest
from fxii import research_quotes as q,broker_evidence,market,strategy_research as r

def test_paper_quotes_independent_of_nonflat_broker(system,monkeypatch):
    store,b,_=system
    primary=b.snapshot()
    primary['free_margin']=0
    primary['balance']=5000000
    monkeypatch.setattr(broker_evidence,'margin',lambda *a:pytest.fail('Research used broker margin'))
    bridge=SimpleNamespace(snapshot=lambda:primary)
    e=SimpleNamespace(bridges=lambda:{'USDJPY':bridge})
    mark,entry=q.feeds(e,primary)
    assert 'USDJPY' in mark and 'USDJPY' in entry
    assert entry['USDJPY'].margin_per_lot_jpy==pytest.approx(primary['ask']*primary['contract_size']*.05)
    from fxii.execution_plan import Limits,research_plan
    p=research_plan(entry['USDJPY'],Limits(150000,150000,150000,150000,150000),'BUY',.05,2,'open')
    assert p['lots']>=.01 and not p['execution_enabled']

@pytest.mark.parametrize('change',[{'age_seconds':36},{'quote_age_seconds':121},{'account':999},{'demo':0},{'symbol':'AUDJPY'},{'tick_value':1}])
def test_research_quote_fails_closed(system,change):
    _,b,_=system;primary=b.snapshot()
    e=SimpleNamespace(bridges=lambda:{'USDJPY':SimpleNamespace(snapshot=lambda:dict(primary,**change))})
    marks,contracts=q.feeds(e,primary)
    assert not marks and not contracts

def test_nonflat_research_tick_uses_paper_equity(system,monkeypatch):
    from fxii import demo_transport,manual_swap as m
    from fxii.config import Settings
    store,b,_=system;primary=b.snapshot();primary['free_margin']=0
    e=SimpleNamespace(store=store,bridge=b,bridges=lambda:{'USDJPY':SimpleNamespace(snapshot=lambda:primary)})
    monkeypatch.setattr(demo_transport,'submit',lambda *a,**k:pytest.fail('Paper dispatched'))
    monkeypatch.setattr(broker_evidence,'margin',lambda *a:pytest.fail('Paper used broker margin'))
    now=time.time()
    mid=(primary['ask']+primary['bid'])/2
    frames={'H1':dict(t=3600,atr=.03,atr_ratio=1,adx=15,ema20=mid,ema50=mid,close=mid,rsi=50,bb_lower=mid-.1,bb_upper=mid+.1,bb_middle=mid),
            'H4':dict(atr_ratio=1,adx=15,ema20=mid,ema50=mid),'M15':dict(change_pct=0,macd=0,macd_signal=0)}
    pairs={'USDJPY':dict(ready=True,frames=frames,positions=[dict(side='BUY')])}
    monkeypatch.setattr(r,'evidence',lambda *a:({'USDJPY':{3600:mid}},{'USDJPY':(int(now//3600)*3600,3600,mid)}))
    ctx={k:dict(direction='NEUTRAL',assessment='sufficient',confidence=.8,leverage=0) for k in ('fundamental','technical')}
    monkeypatch.setattr(r,'ai_context',lambda *a:ctx)
    m.register(store,primary,dict(date=m.day(now),basis='assume_daily',pairs={s:dict(buy='135',sell='-140') if s!='AUDUSD' else dict(buy='0.01',sell='-0.31') for s in r.SYMBOLS}),now)
    store.set('strategy_research_enabled_v1','true')
    r.tick(e,primary,pairs,dict(account=primary['account'],server=primary['server']),Settings(),'open',now)
    out=r.report(store,primary)
    assert out['latest']['positions']['USDJPY']=='LONG'
    assert out['latest']['paper_margin_model']['account_free_margin_used'] is False
    assert next(x for x in out['books'] if x['strategy']=='D_CARRY')['open']==1
    assert len(out['books'])==6 and len(out['latest']['candidates'])==48
    assert next(x for x in out['books'] if x['strategy']=='F_PULLBACK')['open']==0
    f=[x for x in out['latest']['candidates'] if x['strategy']=='F_PULLBACK' and x['symbol']=='USDJPY']
    assert len(f)==2 and all(not x['eligible'] and x['reason']=='Pullback closed-bar evidence unavailable' for x in f)
    assert not (b.path/'demo_v040'/'command.csv').exists()

def test_short_observation_gap_is_logged_without_warning(system):
    store,_,_=system
    market.record_health(store,{'MXNJPY':dict(ready=True)},'open',100)
    market.record_health(store,{'MXNJPY':dict(ready=False,error='Stale quote')},'open',110)
    market.record_health(store,{'MXNJPY':dict(ready=False,error='Stale quote')},'open',150)
    market.record_health(store,{'MXNJPY':dict(ready=True)},'open',170)
    rows=[x for x in store.events() if x['kind']=='observation_gap']
    assert len(rows)==2 and all(x['level']=='INFO' for x in rows)
    assert '60s' in rows[0]['message'] and 'Stale quote' in rows[1]['message']
    assert not any(x['kind']=='feed_health' for x in store.events())

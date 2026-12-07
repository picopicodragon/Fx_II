import json,time
from types import SimpleNamespace
import pytest
from fxii import ai_quality as q,ai_quality_review as review
from fxii.config import Settings

def test_risk_and_timeframes():
    assert q.classify_context('BUY','sufficient',['OBS_TREND_UP'])['level']==1
    assert q.classify_context('BUY','sufficient',['unknown'])['blocking']
    assert q.classify_context('UNKNOWN','insufficient',[])['blocking']
    assert q.classify_context('BUY','sufficient',['INTERVENTION'])['level']==3
    x=q.frame_context({'H1':dict(ema20=149,ema50=150,atr=.2,adx=20,rsi=40,macd=-.2,macd_signal=-.1)})
    assert x['H1']['trend']=='DOWN'

def test_quote_outcomes_no_hindsight_or_gaps():
    quotes=[dict(at=100+i*60,bid=150+i*.01,ask=150.005+i*.01) for i in range(17)]
    x=q.outcome(quotes,100,'BUY',15,2000,.05,.1)
    assert x['status']=='observed' and x['hit'] and x['first_touch']=='TARGET' and x['mfe_bp']>0 and x['mae_bp']<0
    assert q.outcome(quotes,100,'SELL',15,2000)['hit'] is False
    gap=q.outcome(quotes[:2]+quotes[6:],100,'BUY',15,2000)
    assert gap['status']=='observed' and not gap['path_complete'] and 'mfe_bp' not in gap
    assert q.outcome(quotes,101,'BUY',15,2000)['status']=='observed'
    assert q.outcome(quotes,100,'BUY',15,200)['status']=='pending'

def test_macro_and_quotes(system):
    from datetime import datetime,timezone
    store,b,_=system;now=time.time();s=b.snapshot()
    body=dict(currency='USD',indicator='CPI',release_utc=datetime.fromtimestamp(now-60,timezone.utc).isoformat(),consensus=2.9,actual=3.2,previous=2.8,unit='pct',source='operator data',permission_confirmed=True)
    assert q.register_macro(store,body,now)['registered']
    with pytest.raises(ValueError):q.register_macro(store,dict(body,actual=4),now)
    assert q.market_inputs(store,now)['macro'][0]['surprise']==pytest.approx(.3)
    with store.connect() as db:
        q.record_quote(db,s,now);q.record_quote(db,s,now)
        assert db.execute('SELECT COUNT(*) FROM ai_quality_quotes').fetchone()[0]==1
    x=q.report(store,s,Settings(),now)
    assert not x['execution_enabled'] and x['quote_counts']['USDJPY']==1

def test_review_opt_in_and_budget(system):
    store,b,_=system;s=b.snapshot();now=time.time()
    store.put_decision('technical','HOLD',.5,'test',dict(account=s['account'],server=s['server'],symbol='USDJPY',mode='observation',quality_policy=q.POLICY,market_direction='UNKNOWN',evidence={'indicators':{}},risk_flags=[]))
    class Client:
        def __init__(self):self.responses=self;self.calls=0
        def create(self,**kw):
            self.calls+=1;assert kw['model']==review.MODEL
            return SimpleNamespace(status='completed',output_text='{"direction":"BUY","reason":"comparison"}',usage=SimpleNamespace(input_tokens=1000,output_tokens=100))
    cl=Client()
    with pytest.raises(ValueError):review.review(store,s,Settings(),'USDJPY',cl)
    assert cl.calls==0
    x=review.review(store,s,Settings(ai_quality_review_enabled=True),'USDJPY',cl)
    assert not x['execution_enabled'] and cl.calls==1
    assert store.latest_decision('technical')['signal']=='HOLD'
    with pytest.raises(ValueError):review.review(store,s,Settings(ai_quality_review_enabled=True),'USDJPY',cl)
    assert cl.calls==1

def test_local_model_no_execution():
    import math
    from fxii.local_model_quality import research
    a={i*3600:150*math.exp(.001*math.sin(i)) for i in range(160)}
    b={i*3600:100*math.exp(.001*math.sin(i+1)) for i in range(160)}
    now=159*3600+3600
    out=research({'USDJPY':a,'AUDJPY':b},{s:(now,159*3600,0) for s in ('USDJPY','AUDJPY')},now)
    assert len(out)==2 and all(not x['usable'] and not x['execution_enabled'] for x in out)


def test_news_balance_direct_coverage():
    now=10000
    rows=[dict(source=src,title=title,at=now-60,official=True,currencies=currencies) for src,title,currencies in [
        ('www.federalreserve.gov','Fed release',['USD','JPY','MXN','AUD']),('www.boj.or.jp','BOJ release',['USD','JPY','MXN','AUD']),
        ('www.banxico.org.mx','Banxico release',['MXN']),('www.rba.gov.au','RBA release',['AUD'])]]
    out=q.balance_headlines(rows,['USDJPY','MXNJPY'],now)
    assert len(out)==4
    cov=q.coverage(out[:1],['USDJPY'],now)['USDJPY']
    assert cov['base_count']==1 and cov['quote_count']==0

def test_quality_evaluation_uses_server_provenance(system):
    store,b,_=system;s=b.snapshot();now=time.time()
    with store.connect() as db:
        for i in range(17):
            t=now-1000+i*60
            q.record_quote(db,dict(s,bid=150+i*.01,ask=150.005+i*.01),t)
        meta=dict(account=s['account'],server=s['server'],symbol='USDJPY',mode='observation',quality_policy=q.POLICY,market_direction='BUY',market_assessment='sufficient',risk_flags=[])
        for m in (meta,dict(meta,server='wrong')):
            db.execute('INSERT INTO decisions(at,kind,signal,confidence,explanation,metadata) VALUES(?,?,?,?,?,?)',(now-1000,'technical','BUY',.8,'test',json.dumps(m)))
    out=q.report(store,s,Settings(),now)
    assert out['legacy_excluded']==1
    g=next(x for x in out['evaluation']['groups'] if x['horizon_minutes']==15)
    assert g['directional']==1 and g['hit_pct']==100

def test_review_does_not_call_for_missing_data(system,monkeypatch):
    store,b,_=system
    monkeypatch.setattr(review,'review',lambda *a:pytest.fail('Unexpected paid review'))
    assert review.auto_review(store,b.snapshot(),Settings(ai_quality_review_enabled=True),'USDJPY',dict(market_assessment='insufficient',market_direction='UNKNOWN')) is None


def test_local_macro_import_requires_permission(system,tmp_path,monkeypatch):
    from datetime import datetime,timezone
    import os
    store,b,_=system;now=time.time()
    f=tmp_path/'macro.json';f.write_text(json.dumps([dict(currency='USD',indicator='CPI',release_utc=datetime.fromtimestamp(now-60,timezone.utc).isoformat(),consensus=None,actual=3.2,previous=None,unit='pct',source='permitted',permission_confirmed=True)]))
    # Keep the file timestamp and injected observation clock on the same basis.
    # Windows filesystem timestamp precision can otherwise make a just-written file appear future-dated.
    os.utime(f,(now-30,now-30))
    monkeypatch.setenv('FXII_MACRO_FILE',str(f));monkeypatch.delenv('FXII_MACRO_PERMISSION',raising=False)
    assert q.ingest_macro_local(store,now=now)['status']=='disabled'
    monkeypatch.setenv('FXII_MACRO_PERMISSION','1')
    assert q.ingest_macro_local(store,now=now)['accepted']==1
    os.utime(f,(now+30,now+30))
    assert q.ingest_macro_local(store,now=now)['status']=='invalid_or_unavailable'
    os.utime(f,(now-86430,now-86430))
    assert q.ingest_macro_local(store,now=now)['status']=='invalid_or_unavailable'

def test_approved_review_model_and_cost(system):
    store,b,_=system;s=b.snapshot()
    store.put_decision('technical','HOLD',.5,'test',dict(account=s['account'],server=s['server'],symbol='USDJPY',mode='observation',quality_policy=q.POLICY,market_direction='UNKNOWN',evidence={'indicators':{}},risk_flags=[]))
    class Client:
        def __init__(self):self.responses=self
        def create(self,**kw):
            assert kw['model']=='gpt-6-luna'
            return SimpleNamespace(status='completed',output_text='{"direction":"UNKNOWN","reason":"comparison"}',usage=SimpleNamespace(input_tokens=1000,output_tokens=100))
    settings=Settings(ai_quality_review_enabled=True,ai_quality_review_model='gpt-6-luna')
    x=review.review(store,s,settings,'USDJPY',Client())
    assert x['model']=='gpt-6-luna'
    assert x['cost_jpy']==pytest.approx(.00015*180*1.5)
    assert q.report(store,s,settings)['reviews'][0]['model']=='gpt-6-luna'
    with pytest.raises(ValueError):Settings(ai_quality_review_model='unapproved-model')

import pytest
from dataclasses import replace
from fxii.execution_plan import Contract
from fxii.dispatch_envelope import envelope,wire_limits

def example():
    c=Contract('AUDUSD',.66379,.66386,100000,.00001,159.671,.01,20,.01,159.671,1,1,424000,0)
    r=dict(lots=.02,sl=.66555,tp=.66115,planned_loss_jpy=562.04192)
    return c,r

def test_rejected_order_replay():
    c,r=example();b=envelope(c,r,'SELL',2250,300000,84)
    payload=dict(equity=150000,loss=r['planned_loss_jpy'],notional=.66379*2000*159.671,dispatch_envelope=b)
    loss,gross=wire_limits('AUDUSD',payload)
    for points in (-5,-1,0,1,5):
        for conversion in (c.quote_to_jpy,b['conversion_high']):
            p=c.bid+points*c.tick
            assert abs(p-r['sl'])*2000*conversion<=loss+.01
            assert p*2000*conversion<=gross+.01
            assert abs(r['tp']-p)>=1.3*abs(p-r['sl'])
    assert abs(c.bid-6*c.tick-r['sl'])*2000*b['conversion_high']>loss+.01
    assert (c.bid+6*c.tick)*2000*b['conversion_high']>gross+.01
    assert loss+84+.01<=2250 and gross+.01<=300000

def test_caps_are_not_relaxed():
    c,r=example();b=envelope(c,r,'SELL',647,211977,84)
    assert b['loss_limit_jpy']+84+.01<647
    assert b['notional_limit_jpy']+.01<211977
    with pytest.raises(ValueError,match='No dispatch headroom'):envelope(c,r,'SELL',646,300000,84)
    p=dict(equity=150000,loss=r['planned_loss_jpy'],notional=.66379*2000*159.671,dispatch_envelope=dict(b,loss_limit_jpy=900))
    with pytest.raises(ValueError):wire_limits('AUDUSD',p)
    with pytest.raises(ValueError):wire_limits('AUDUSD',dict(p,dispatch_envelope=None))

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_jpy_envelope(side):
    c=Contract('USDJPY',159.666,159.671,100000,.001,100,.01,20,.01,1,1,1,640000,0)
    price=c.ask if side=='BUY' else c.bid
    sign=1 if side=='BUY' else -1
    r=dict(lots=.01,sl=price-sign*.1,tp=price+sign*.15,planned_loss_jpy=100.)
    b=envelope(c,r,side,1500,300000)
    assert b['loss_limit_jpy']==pytest.approx(105)
    assert b['notional_limit_jpy']==pytest.approx((price+.005)*1000)
    assert b['conversion_high']==1

def test_actual_transport_serializes_limits(system,monkeypatch):
    import time,json
    from types import SimpleNamespace
    from fxii import demo_transport as t
    store,bridge,_=system;q=bridge.snapshot()
    e=SimpleNamespace(store=store,bridge=bridge)
    monkeypatch.setenv('FXII_DEMO_EXECUTION','1')
    monkeypatch.setattr(t,'evidence',lambda *a:dict(version=t.EXECUTOR_VERSION,enabled=True,trade_allowed=True,orders=0))
    monkeypatch.setattr(bridge,'token',lambda:'a'*64)
    store.set('demo_mode_v1','auto')
    c,r=example();b=envelope(c,r,'SELL',2250,300000,84)
    p=dict(side='SELL',lots=r['lots'],sl=r['sl'],tp=r['tp'],loss=r['planned_loss_jpy'],equity=150000,notional=.66379*2000*159.671,dispatch_envelope=b)
    t.submit(e,q,'AUDUSD','OPEN',p,1)
    row=(bridge.path/'demo_v040'/'command.csv').read_text().strip().split('|')
    assert len(row)==15 and float(row[11])==b['loss_limit_jpy'] and float(row[13])==b['notional_limit_jpy']
    assert float(row[7])==.02 and float(row[8])==r['sl'] and float(row[9])==r['tp']
    with store.connect() as db:
        saved=json.loads(db.execute('SELECT payload FROM demo_transport').fetchone()[0])
    assert saved['loss']==562.04192 and saved['dispatch_envelope']==b

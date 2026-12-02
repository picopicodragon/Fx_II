from dataclasses import replace
import pytest
from fxii.execution_plan import Contract,Limits,plan

def contract(symbol="USDJPY"):
    return Contract(symbol,159.30,159.305,100000,.001,100,.01,20,.01,1,1,1,640000,0)

def limits():
    return Limits(150000,5000000,150000,150000,150000)

def run(c=None,l=None,**kw):
    args=dict(side="BUY",atr=.1,advisory=3,confidence=.8,fund_side="BUY",decision_age=1,fund_age=1,market="open",demo=True,margin_verified=True,consistent=True)
    args.update(kw)
    return plan(c or contract(),l or limits(),**args)

def test_usdjpy_virtual():
    r=run()
    assert r["lots"]==.02
    assert r["execution_enabled"] is False
    assert r["planned_loss_jpy"]<=1500

def test_audusd_conversion():
    c=Contract("AUDUSD",.65,.65005,100000,.00001,159,.01,20,.01,159,1,1,420000,0)
    r=run(c,atr=.001,advisory=2)
    assert r["lots"]>=.01 and r["planned_loss_jpy"]<=1500

@pytest.mark.parametrize("patch",[dict(demo=False),dict(margin_verified=False),dict(consistent=False),dict(market="weekend"),dict(confidence=.7),dict(fund_side="SELL"),dict(decision_age=7201),dict(advisory=0)])
def test_reject(patch):
    with pytest.raises(ValueError):run(**patch)

def test_loss_limit():
    with pytest.raises(ValueError):run(l=replace(limits(),daily_start=160000))

def test_minimum():
    with pytest.raises(ValueError):run(l=replace(limits(),equity=10000))

def test_conversion_stale():
    with pytest.raises(ValueError):run(c=replace(contract(),conversion_age=121))


@pytest.mark.parametrize("minutes",[30,60,180,360,1440])
def test_configurable_cooldown_boundary(minutes):
    from fxii.execution_plan import research_plan
    allowed=replace(limits(),minutes_since_trade=minutes,min_minutes_between_trades=minutes)
    blocked=replace(allowed,minutes_since_trade=minutes-0.01)
    assert run(l=allowed)["lots"]>0
    assert research_plan(contract(),allowed,"BUY",.1,2,"open")["lots"]>0
    with pytest.raises(ValueError,match="cooldown"):run(l=blocked)
    with pytest.raises(ValueError,match="cooldown"):research_plan(contract(),blocked,"BUY",.1,2,"open")

@pytest.mark.parametrize("value",[0,29,1441,60.5,True])
def test_invalid_cooldown(value):
    from fxii.config import Settings
    with pytest.raises(ValueError):Settings(min_minutes_between_trades=value)
    with pytest.raises(ValueError,match="Invalid trade cooldown"):
        run(l=replace(limits(),minutes_since_trade=1440,min_minutes_between_trades=value))

def test_cooldown_settings_persist_and_ui(system,monkeypatch):
    from pathlib import Path
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.config import load_settings
    from fxii.multi_engine import MultiEngine
    store,bridge,_=system
    monkeypatch.setattr(webapp,'engine',MultiEngine(store,bridge))
    client=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
    headers={'X-FXII-Token':client.get('/api/bootstrap').json()['token']}
    assert load_settings().min_minutes_between_trades==180
    assert client.post('/api/settings',json={'min_minutes_between_trades':60}).status_code==401
    response=client.post('/api/settings',headers=headers,json={'min_minutes_between_trades':60})
    assert response.status_code==200
    assert response.json()['min_minutes_between_trades']==60
    assert load_settings().min_minutes_between_trades==60
    assert client.post('/api/settings',headers=headers,json={'min_minutes_between_trades':29}).status_code==422
    assert load_settings().min_minutes_between_trades==60
    static=Path(__file__).resolve().parents[1]/'fxii'/'static'
    assert 'id="min_minutes_between_trades" type="number" min="30" max="1440" step="1" required' in (static/'index.html').read_text(encoding='utf-8')
    assert (static/'app.js').read_text(encoding='utf-8').count("'min_minutes_between_trades'")==2

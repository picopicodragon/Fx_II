import json
import os
import time
from types import SimpleNamespace
import pytest
from fxii.ai import analyze, BudgetExceeded
from fxii.bridge import Bridge
from fxii.config import Settings,load_settings
from fxii.engine import Engine
from fxii.indicators import features
from fxii.risk import size_and_stops,validate_quote,RiskRejected,controls


def test_bridge_and_indicators(system):
    store,bridge,_=system
    s=bridge.snapshot();assert s['demo']==1 and s['spread_pips']==pytest.approx(1.5)
    assert bridge.positions()==[]
    f=features(*(bridge.bars(x) for x in ('H1','H4','D1')))
    assert f['H1']['atr14']>0 and f['trend']=='UP'
    validate_quote(s,Settings())


def test_lot_fits_equity_cap(system):
    _,bridge,_=system
    s=bridge.snapshot()
    order=size_and_stops(s,.09,'BUY',Settings())
    assert order['risk_pct']<=1.0
    assert order['sl']<s['bid'] and order['tp']>s['ask']
    assert order['lots']>0
    sell=size_and_stops(s,.09,'SELL',Settings())
    assert sell['sl']>s['ask'] and sell['tp']<s['bid']


def test_does_not_force_minimum_lot(system):
    _,bridge,_=system
    s=bridge.snapshot();s['equity']=100;s['min_lot']=1.0
    with pytest.raises(RiskRejected):size_and_stops(s,.1,'BUY',Settings())


def test_fail_closed_stale_and_live(system):
    store,bridge,state=system
    s=bridge.snapshot();s['quote_age_seconds']=500
    with pytest.raises(RiskRejected):validate_quote(s,Settings())
    s=bridge.snapshot();s['demo']=0
    with pytest.raises(RiskRejected):validate_quote(s,Settings())


def test_pending_ack_and_never_resend(system):
    store,bridge,_=system
    engine=Engine(store,bridge)
    id=engine.manual('BUY',confirmation='BUY')
    assert id>=1_700_000_000_000
    assert store.pending()['id']==id
    assert (bridge.path/'command.csv').read_text().split('|')[4]=='BUY'
    with pytest.raises(RuntimeError):engine.manual('SELL',confirmation='SELL')
    (bridge.path/'ack.csv').write_text(f'{id}|OK|OPENED|33333\n',encoding='ascii')
    engine.poll_ack()
    assert store.pending() is None
    assert store.commands()[0]['status']=='done'
    assert float(store.get('last_trade_at'))>0


def test_quote_rejection_prevents_manual_command(system):
    store,bridge,_=system
    engine=Engine(store,bridge)
    with pytest.raises(RiskRejected):engine.manual('CLOSE',ticket=123,confirmation='CLOSE 123')
    with pytest.raises(RiskRejected):engine.manual('BUY',confirmation='bad confirmation')
    assert not store.commands()


def test_daily_and_dd_killswitch(system):
    store,bridge,_=system
    s=bridge.snapshot()
    controls(store,s,Settings(),[])
    store.set('equity_high','3000000')
    with pytest.raises(RiskRejected):controls(store,s,Settings(),[])


def test_config_guards(system):
    with pytest.raises(ValueError):Settings(demo_only=False)
    with pytest.raises(ValueError):Settings(symbol='EURUSD')
    with pytest.raises(ValueError):Settings(risk_per_trade_pct=5.01)
    with pytest.raises(ValueError):Settings(technical_times_jst=['12:00'])
    with pytest.raises(ValueError):Settings(rss_urls=['http://127.0.0.1/private'])


def test_monthly_reservation_atomic(system):
    store,_,_=system
    from datetime import datetime
    from zoneinfo import ZoneInfo
    month=datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m')
    for _ in range(6):assert store.reserve('test',15,100,month) is not None
    assert store.reserve('test',15,100,month) is None
    assert store.month_spent(month)==90


class FakeClient:
    def __init__(self):self.responses=self
    def create(self,**kwargs):
        assert kwargs['store'] is False
        assert kwargs['text']['format']['strict'] is True
        return SimpleNamespace(status='completed',output_text=json.dumps({'signal':'HOLD','confidence':.81,'reason':'方向性不足','risk_flags':[]}),
                               usage=SimpleNamespace(input_tokens=1200,output_tokens=80))


def test_structured_response_api_and_budget(system):
    store,bridge,_=system
    x=analyze(store,Settings(), 'technical',{'data':'safe','positions':[]},150,client=FakeClient())
    assert x['signal']=='HOLD' and x['confidence']==.81
    from datetime import datetime
    from zoneinfo import ZoneInfo
    assert store.month_spent(datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m'))==pytest.approx((1200*.4+80*1.6)/1_000_000*180*1.5)


def test_safe_settings_update(system):
    store,bridge,_=system
    e=Engine(store,bridge)
    updated=e.update_settings({'monthly_api_budget_jpy':1800,'auto_trade':False})
    assert load_settings().monthly_api_budget_jpy==1800
    assert not updated.auto_trade
    with pytest.raises(ValueError):e.update_settings({'demo_only':False})
    with pytest.raises(ValueError):e.update_settings({'model':'gpt-6'})


def test_bars_reject_partial_data(system):
    _,bridge,_=system
    (bridge.path/'bars_H1.csv').write_text('missing|fields\n')
    with pytest.raises(ValueError):bridge.bars('H1')


def test_closed_trade_journal_and_performance(system):
    store,bridge,_=system
    import time
    at=int(time.time())
    (bridge.path/'history.csv').write_text(f'713|BUY|0.25|149.2|149.7|12500|350|-70|{at-600}|{at-60}|260112|USDJPY\n')
    count=store.import_trades(bridge.history())
    assert count==1
    assert store.import_trades(bridge.history())==0
    trades,performance=store.trades()
    assert len(trades)==1 and performance['total']==1
    assert performance['net']==12780 and performance['win_rate_pct']==100

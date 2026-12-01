from datetime import datetime
from types import SimpleNamespace
import json,pytest
from fxii.rollover_strategy import window,scenario,exit_reason,hypothetical_credit
from fxii.manual_swap import JST

def at(m,d=2,month=12):
    return datetime(2026,month,d,5+m//60, m%60,tzinfo=JST).timestamp()

def test_windows():
    assert window(at(60))==at(120)
    for t in (at(29),at(91),at(60,d=5),at(60,d=7)):
        with pytest.raises(ValueError):window(t)
    t=datetime(2026,7,8,5,0,tzinfo=JST).timestamp()
    assert window(t)==t+3600

def test_cost_and_hypothetical_credit(monkeypatch):
    import fxii.rollover_strategy as r
    monkeypatch.setattr(r,'cash',lambda *a:100)
    c=SimpleNamespace(symbol='USDJPY',size=100000,quote_to_jpy=1,ask=150.005,bid=150,tick=.001)
    x=scenario(c,{'lots':.01},'BUY',{'basis':'assume_daily'},{},-.001,at(60))
    assert x['swap_jpy']==100 and x['stress_jpy']>0
    row=dict(detail=json.dumps(x),opened=at(60),daily_swap=100)
    assert exit_reason(row,c,at(120)+1800,'TIME')=='ROLLOVER_EXIT'
    assert hypothetical_credit(row,at(120)+1800,'ROLLOVER_EXIT')==100
    assert hypothetical_credit(row,at(120)+1800,'SL')==0
    assert hypothetical_credit(row,at(120)+5401,'ROLLOVER_TIMEOUT')==0
    monkeypatch.setattr(r,'cash',lambda *a:13)
    with pytest.raises(ValueError,match='stressed'):scenario(c,{'lots':.01},'BUY',{'basis':'assume_daily'},{},-.001,at(60))

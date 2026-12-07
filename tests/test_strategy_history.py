import json,time
import pytest
from fxii.strategy_history import report,STRATEGIES

def book(db,key,s,at):
    db.execute('INSERT INTO strategy_books(account,server,strategy,capital,started,day,daily,high) VALUES(?,?,?,?,?,?,?,?)',(*key,s,150000,at,'2026-12-07',150000,150000))

def trade(db,key,s,at,closed,pnl,swap,bar):
    return db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail,closed,pnl,hypothetical_swap) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,s,'USDJPY','BUY',bar,at,at+3600,150,.01,100000,149,151,0,'{}',closed,pnl,swap)).lastrowid

def test_history_scope_baseline_no_fake_start_or_trials(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=time.time()
    with store.connect() as db:
        book(db,key,'A_TREND',now-200000)
        book(db,key,'G_FUND',now-1000)
        book(db,(999,key[1]),'A_TREND',now-200000)
        t=trade(db,key,'A_TREND',now-190000,now-180000,1000,5,1)
        trade(db,key,'A_TREND',now-3000,now-2000,-500,-2,2)
        trade(db,key,'A_TREND',now-1000,None,None,None,3)
        trade(db,(999,key[1]),'A_TREND',now-1000,now-500,99999,0,1)
        db.execute("INSERT INTO strategy_exit_trials(trade_id,variant,atr,closed,pnl,hypothetical_swap) VALUES(?,'TP-00',.1,?,?,0)",(t,now-180000,99999))
        rows=[dict(strategy='A_TREND',eligible=i==0) for i in range(8)]
        shadow=[dict(strategy='G_FUND',eligible=False) for i in range(8)]
        db.execute('INSERT INTO strategy_evaluations VALUES(?,?,?,?,?)',(*key,int(now//3600)*3600,now-10,json.dumps(dict(candidates=rows,shadow_candidates=shadow))))
    d=report(store,q,1,now)
    assert d['account_ready'] and not d['execution_enabled'] and len(d['books'])==12
    a,g=d['books'][0],d['books'][6]
    assert a['points'][0]['price_pnl']==1000 and a['points'][0]['at']==now-86400
    assert a['summary']['price_pnl']==500 and a['summary']['hypothetical_net']==503
    assert a['summary']['closed']==2 and a['summary']['open']==1 and a['summary']['win_rate']==50
    assert a['summary']['realized_max_dd']==pytest.approx(500/151000*100)
    assert g['points'][0]['at']==now-1000 and g['summary']['win_rate'] is None
    assert d['books'][1]['status']=='not_started' and d['books'][1]['points']==[]
    assert a['activity'][0]['eligible_hours']==1 and g['activity'][0]['eligible_hours']==0
    assert g['activity'][0]['last_at']==now-10
    assert report(store,q,7,now)['from']==now-200000
    assert g['activity'][0]['observed_hours']==1 and d['recent_trade_count']==2
    assert report(store,dict(q,account=999),0,now)['books'][0]['summary']['price_pnl']==99999
    assert not report(store,dict(q,age_seconds=36),1,now)['account_ready']

def test_missing_realized_is_not_zero_and_future_close_hidden(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=time.time()
    with store.connect() as db:
        book(db,key,'A_TREND',now-1000);book(db,key,'G_FUND',now-1000)
        trade(db,key,'A_TREND',now-500,now-100,None,0,1)
        trade(db,key,'G_FUND',now-500,now+100,10,0,1)
    d=report(store,q,0,now)
    assert d['books'][0]['status']=='invalid_history'
    assert d['books'][6]['summary']['open']==1 and d['books'][6]['summary']['price_pnl']==0
    assert next(r for r in d['recent_trades'] if r['strategy']=='G_FUND')['pnl'] is None

def test_history_api_auth_and_read_only(system):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,_=system;old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        assert c.get('/api/strategy-history').status_code==401
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        assert c.get('/api/strategy-history?days=2',headers=h).status_code==422
        d=c.get('/api/strategy-history?days=7',headers=h).json()
        assert d['account_ready'] and len(d['books'])==12 and all(x['status']=='not_started' for x in d['books'])
        with store.connect() as db:assert db.execute('SELECT COUNT(*) FROM strategy_books').fetchone()[0]==0
    finally:webapp.engine=old

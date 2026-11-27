from dataclasses import replace
from fxii.store import Store
from fxii.config import Settings
from fxii.execution_plan import Contract
from fxii.comparison import cycle,report

def quotes():
    return {s:Contract(s,b,a,100000,.001,100,.01,20,.01,1,1,0,margin,0) for s,b,a,margin in [('USDJPY',159.3,159.305,640000),('MXNJPY',8.12,8.125,33000),('AUDJPY',106.3,106.305,425000)]}

def test_independent_books(tmp_path):
    db=Store(tmp_path/'x.db');q=quotes();now=1800000000
    d=dict(id=1,side='BUY',fund_side='BUY',confidence=.8,atr=.1,advisory=3,at=now-1,fund_at=now-1,consistent=True,dynamic_cap=2)
    for _ in range(2):cycle(db,123,'Demo',q,{'USDJPY':d},Settings(),'open',enabled=True,demo=True,now=now)
    r=report(db,123,'Demo',q)['books']
    assert [len(x['positions']) for x in r]==[1,1,0,0]
    assert r[0]['positions'][0]['lots']>=r[1]['positions'][0]['lots']
    q['USDJPY']=replace(q['USDJPY'],bid=158.9,ask=158.905)
    cycle(db,123,'Demo',q,{},Settings(),'open',enabled=False,demo=True,now=now+5)
    r=report(db,123,'Demo',q)['books']
    assert [x['closed_count'] for x in r]==[1,1,0,0]
    assert all(x['realized_price_pnl_jpy']<0 for x in r[:2])
    assert not db.commands()

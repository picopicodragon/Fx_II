import time
from fxii.store import Store

def test_same_minute_complete_four_pairs_and_scope(system):
    store,b,_=system;s=b.snapshot();key=(s['account'],s['server']);now=int(time.time()//60)*60
    pairs=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
    with store.connect() as db:
        for t,n in ((now-180,4),(now-120,3),(now-60,4)):
            for i,p in enumerate(pairs[:n]):
                db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,p,t,0,0,10-i,99))
        db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,'EURJPY',now-120,0,0,500,0))
        db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(key[0]+1,key[1],'AUDUSD',now-120,0,0,999,0))
        db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(key[0],'OTHER','AUDUSD',now-120,0,0,999,0))
        for p in pairs:db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,p,now+60,0,0,999,0))
    out=store.portfolio_floating_range(*key,1,now)
    assert [r['floating'] for r in out['samples']]==[34,None,34]
    assert out['complete_count']==2 and out['incomplete_count']==1
    assert out['samples'][1]['pair_count']==3
    assert store.portfolio_floating_range(key[0]+2,key[1],1,now)['samples']==[]

def test_latest_bucket_does_not_sum_different_minutes(system):
    store,b,_=system;s=b.snapshot();key=(s['account'],s['server']);now=int(time.time()//300)*300+240
    pairs=('USDJPY','MXNJPY','AUDJPY','AUDUSD')
    with store.connect() as db:
        for p in pairs:db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,p,now-180,0,0,-1,0))
        for p in pairs[:3]:db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,p,now-60,0,0,1,0))
    out=store.portfolio_floating_range(*key,7,now)
    assert len(out['samples'])==1 and out['samples'][0]['at']==now-60
    assert out['samples'][0]['floating'] is None


def test_zero_is_valid_and_partial_history_does_not_look_flat(system):
    store,b,_=system;s=b.snapshot();key=(s['account'],s['server']);now=int(time.time()//60)*60
    with store.connect() as db:
        for symbol,pnl in [('USDJPY',20),('MXNJPY',-10),('AUDJPY',0),('AUDUSD',-10)]:
            db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,symbol,now-60,0,0,pnl,50))
        db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,'USDJPY',now,0,0,0,0))
    out=store.portfolio_floating_range(*key,1,now)
    assert [r['floating'] for r in out['samples']]==[0,None]
    assert out['complete_count']==1 and out['incomplete_count']==1


def test_all_account_sample_series_same_minute(system):
    store,b,_=system;s=b.snapshot();key=(s['account'],s['server']);now=int(time.time()//60)*60
    with store.connect() as db:
        for i,p in enumerate(('USDJPY','MXNJPY','AUDJPY','AUDUSD')):
            db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,p,now-60,.01*i,.02*i,10-i,i-2))
        db.execute('INSERT INTO pair_samples VALUES(?,?,?,?,?,?,?,?)',(*key,'USDJPY',now,0,0,0,0))
    rows=store.portfolio_floating_range(*key,1,now)['samples']
    import pytest
    assert rows[0]['buy']==pytest.approx(.06) and rows[0]['sell']==pytest.approx(.12)
    assert rows[0]['floating']==34 and rows[0]['swap']==-2
    assert all(rows[1][k] is None for k in ('buy','sell','floating','swap'))

def test_portfolio_realized_scoped_grouped_and_separate_commission(system):
    store,b,_=system;s=b.snapshot();key=(s['account'],s['server']);now=int(time.time())
    def add(db,account,server,sym,ticket,at,pnl,swap,fee):
        db.execute('INSERT INTO pair_trades VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(account,server,sym,ticket,'BUY',.01,150,151,pnl,swap,fee,pnl+swap+fee,at-100,at))
    with store.connect() as db:
        add(db,*key,'USDJPY',1,now-60,100,-5,-2)
        add(db,*key,'AUDUSD',2,now-60,-30,2,-1)
        add(db,*key,'MXNJPY',3,now,-10,4,-1)
        add(db,key[0]+1,key[1],'USDJPY',4,now,999,0,0)
        add(db,key[0],'OTHER','USDJPY',5,now,999,0,0)
        add(db,*key,'EURJPY',6,now,999,0,0)
        db.execute('INSERT OR IGNORE INTO balance_adjustments VALUES(?,?,?,?,?,?)',(key[0],9,now,1000,'adjustment',6))
    x=store.portfolio_realized(*key)
    assert x['trade_count']==3 and len(x['samples'])==2
    assert x['samples'][0]==dict(at=now-60,net=64,pnl=70,swap=-3,commission=-3)
    assert x['samples'][1]==dict(at=now,net=57,pnl=60,swap=1,commission=-4)
    assert store.portfolio_realized(key[0]+2,key[1])['status']=='no_acquired_trades'
    with store.connect() as db:add(db,*key,'AUDJPY',1,now,100,0,0)
    assert store.portfolio_realized(*key)['status']=='invalid_history'

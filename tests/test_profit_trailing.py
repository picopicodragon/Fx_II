import json
from dataclasses import replace
import pytest
from fxii import profit_trailing as p
from fxii import strategy_research as r
from fxii.execution_plan import Contract

@pytest.mark.parametrize('side,entry,sl,target,peak,retrace,line',[('BUY',150,149,150.3,150.75,150.6,150.6),('SELL',150,151,149.7,149.25,149.4,149.4)])
def test_target_then_retrace(side,entry,sl,target,peak,retrace,line):
    sign=1 if side=='BUY' else -1
    a,m,l,x=p.advance(side,entry,sl,target,entry+sign*.2,p.PRIMARY,.1)
    assert not a and x is None and l is None
    a,m,l,x=p.advance(side,entry,sl,target,target,p.PRIMARY,.1,a,m)
    assert a and x is None
    a,m,l,x=p.advance(side,entry,sl,target,peak,p.PRIMARY,.1,a,m)
    assert x is None and l==pytest.approx(line)
    a,m,l,x=p.advance(side,entry,sl,target,retrace+sign*.01,p.PRIMARY,.1,a,m)
    assert x is None and l==pytest.approx(line)
    assert p.advance(side,entry,sl,target,retrace,p.PRIMARY,.1,a,m)[3]=='TRAIL'
    assert p.advance(side,entry,sl,target,sl,p.PRIMARY,.1,a,m)[3]=='SL'
    assert p.advance(side,entry,sl,target,target,'TP-00',.1)[3]=='TP'

@pytest.mark.parametrize('variant,fraction',[('TR-10',.9),('TR-20',.8),('TR-30',.7),('TR-40',.6)])
def test_variant_lines(variant,fraction):
    a,m,l,x=p.advance('BUY',100,99,101,102,variant,.5)
    assert a and m==2 and l==pytest.approx(100+2*fraction) and x is None
    assert p.advance('BUY',100,99,101,100+2*fraction,variant,.5,a,m)[3]=='TRAIL'

def test_atr_and_gap():
    a,m,l,x=p.advance('BUY',100,99,101,102,'TR-ATR',.5)
    assert l==101.5 and x is None
    assert p.advance('BUY',100,99,101,98,'TR-ATR',.5,a,m)[3]=='SL'

def test_paired_persistence_and_legacy(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=100000.
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    with store.connect() as db:
        for s in ('A_TREND','D_CARRY'):
            db.execute('INSERT INTO strategy_books(account,server,strategy,capital,started,day,daily,high) VALUES(?,?,?,?,?,?,?,?)',(*key,s,150000,now,'day',150000,150000))
            cur=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,s,'USDJPY','BUY',1,now,now+9999,150,.01,100000,149,150.3,0,json.dumps({'exit_policy':p.POLICY}) if s=='D_CARRY' else '{}'))
            if s=='D_CARRY':p.register(db,cur.lastrowid,.1)
    def mark(price,at,mode='open'):
        q1=replace(c,bid=price,ask=price+.005)
        with store.connect() as db:
            p.mark(db,key,{'USDJPY':q1},mode,at)
            for book in db.execute('SELECT * FROM strategy_books').fetchall():
                r.mark_book(db,(*key,book['strategy']),book,{'USDJPY':q1},mode,at,'day')
    mark(150.31,now+1)
    with store.connect() as db:
        assert db.execute("SELECT reason FROM strategy_trades WHERE strategy='A_TREND'").fetchone()[0]=='TP'
        assert db.execute("SELECT closed FROM strategy_trades WHERE strategy='D_CARRY'").fetchone()[0] is None
        assert p.report(db,key)['complete_cohorts']==0
    mark(150.75,now+2)
    mark(150.95,now+3,'weekend')
    with store.connect() as db:
        row=db.execute("SELECT peak,trail_price FROM strategy_exit_trials WHERE variant='TR-20'").fetchone()
        assert row['peak']==pytest.approx(.75) and row['trail_price']==pytest.approx(150.6)
    mark(150.59,now+4)
    with store.connect() as db:
        primary=db.execute("SELECT reason,pnl FROM strategy_trades WHERE strategy='D_CARRY'").fetchone()
        assert primary['reason']=='TRAIL' and primary['pnl']==pytest.approx(590)
        assert p.report(db,key)['complete_cohorts']==0
    mark(150.4,now+5)
    with store.connect() as db:
        out=p.report(db,key)
        assert out['complete_cohorts']==1 and out['cohort_count']==1
        assert len(out['groups'])==6
        fixed=next(x for x in out['groups'] if x['variant']=='TP-00')
        assert fixed['matched_price_pnl']==pytest.approx(310)
        trail=next(x for x in out['groups'] if x['variant']=='TR-20')
        assert trail['mean_peak_retention_pct']==pytest.approx(100*.59/.75)
        assert p.report(db,(key[0]+1,key[1]))['cohort_count']==0
    assert r.report(store,q)['exit_research']['complete_cohorts']==1

def test_mixed_exit_policy_blocks_selection():
    assert r.advisory([{'mixed_exit_policy':True}],0)['status']=='mixed_exit_policy_history_review_required'


def test_variant_deadline_and_missing_quote(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=100000.
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    with store.connect() as db:
        cur=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,'B_LEAD','USDJPY','BUY',1,now,now+60,150,.01,100000,149,150.3,0,'{}'))
        p.register(db,cur.lastrowid,.1)
        p.mark(db,key,{},'open',now+61)
        assert p.report(db,key)['complete_cohorts']==0
        p.mark(db,key,{'USDJPY':c},'open',now+62)
        assert p.report(db,key)['complete_cohorts']==1
        assert {row[0] for row in db.execute('SELECT reason FROM strategy_exit_trials')}=={'TIME'}

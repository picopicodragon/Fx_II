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
        assert len(out['groups'])==11
        assert out['expanded_complete_cohorts']==1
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


@pytest.mark.parametrize('side',['BUY','SELL'])
@pytest.mark.parametrize('variant,kept',[('TR-10F',1.8),('TR-20F',1.6),('TR-30F',1.4),('TR-40F',1.2),('TR-ATRF',1.5)])
def test_floor_variants_target_then_peak(side,variant,kept):
    sign=1 if side=='BUY' else -1
    entry=100;sl=entry-sign;target=entry+sign
    a,m,l,x=p.advance(side,entry,sl,target,entry+sign*.8,variant,.5)
    assert not a and l is None and x is None
    a,m,l,x=p.advance(side,entry,sl,target,target,variant,.5,a,m)
    assert a and l==pytest.approx(target) and x is None
    assert p.advance(side,entry,sl,target,target,variant,.5,a,m)[3]=='TRAIL'
    a,m,l,x=p.advance(side,entry,sl,target,entry+sign*2,variant,.5,a,m)
    assert a and m==pytest.approx(2) and l==pytest.approx(entry+sign*kept) and x is None
    assert p.advance(side,entry,sl,target,entry+sign*(kept+.01),variant,.5,a,m)[3] is None
    assert p.advance(side,entry,sl,target,entry+sign*kept,variant,.5,a,m)[3]=='TRAIL'
    assert p.advance(side,entry,sl,target,sl,variant,.5,a,m)[3]=='SL'

@pytest.mark.parametrize('side',['BUY','SELL'])
def test_floor_binds_before_normal_trailing(side):
    sign=1 if side=='BUY' else -1
    a,m,l,x=p.advance(side,100,100-sign,100+sign,100+sign*1.05,'TR-20F',.5)
    assert a and x is None and l==pytest.approx(100+sign)
    assert p.advance(side,100,100-sign,100+sign,100+sign*.9,'TR-20F',.5,a,m)[3]=='TRAIL'
    assert p.advance(side,100,100-sign,100+sign,100+sign*.9,'TR-20',.5,a,m)[3] is None

def test_no_backfill_and_matched_cohort_separation_with_gap(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=100000.
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    with store.connect() as db:
        def create(bar):
            return db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,'A_TREND','USDJPY','BUY',bar,now,now+9999,150,.01,100000,149,150.3,0,'{}')).lastrowid
        old=create(1)
        # A historical completed cohort must also have a closed parent book trade.
        # Preserve the production unique index enforcing one open trade per strategy.
        db.execute('UPDATE strategy_trades SET opened=?,deadline=?,closed=?,exit=?,pnl=?,hypothetical_swap=?,reason=? WHERE id=?',(now-10000,now-1,now-1,150.2,200,0,'TIME',old))
        for v in p.LEGACY_VARIANTS:
            db.execute('INSERT INTO strategy_exit_trials(trade_id,variant,atr,closed,exit,pnl,hypothetical_swap,reason) VALUES(?,?,?,?,?,?,?,?)',(old,v,.1,now-1,150.2,200,0,'TIME'))
        new=create(2);p.register(db,new,.1)
        x=p.report(db,key)
        assert x['complete_cohorts']==1 and x['expanded_cohort_count']==1 and x['expanded_complete_cohorts']==0 and x['legacy_only_cohort_count']==1
        p.mark(db,key,{'USDJPY':replace(c,bid=150.3,ask=150.305)},'open',now+1)
        row=db.execute("SELECT armed,trail_price,closed FROM strategy_exit_trials WHERE trade_id=? AND variant='TR-20F'",(new,)).fetchone()
        assert row['armed']==1 and row['trail_price']==pytest.approx(150.3) and row['closed'] is None
        p.mark(db,key,{},'open',now+2)
        p.mark(db,key,{'USDJPY':replace(c,bid=150.8,ask=150.805)},'weekend',now+3)
        p.mark(db,key,{'USDJPY':replace(c,bid=150.1,ask=150.105)},'open',now+4)
        x=p.report(db,key)
        assert x['complete_cohorts']==2 and x['expanded_complete_cohorts']==1
        assert db.execute('SELECT COUNT(*) FROM strategy_exit_trials WHERE trade_id=?',(old,)).fetchone()[0]==6
        g=next(g for g in x['groups'] if g['variant']=='TR-20F')
        assert g['floor_shortfall_count']==1 and g['floor_armed_closed']==1
        assert g['expanded_price_pnl']==pytest.approx(100) and g['expanded_delta_vs_fixed']==pytest.approx(-200)
        fixed=next(g for g in x['groups'] if g['variant']=='TP-00')
        assert fixed['matched_closed']==2 and fixed['expanded_matched_closed']==1
        assert fixed['expanded_delta_vs_fixed']==0

def test_sell_floor_exit_uses_ask_not_bid(system):
    store,b,_=system;q=b.snapshot();key=(q['account'],q['server']);now=100000.
    c=Contract('USDJPY',150,150.005,100000,.001,100,.01,20,.01,1,1,1,600000,0)
    with store.connect() as db:
        trade=db.execute('INSERT INTO strategy_trades(account,server,strategy,symbol,side,bar,opened,deadline,entry,lots,size,sl,tp,daily_swap,detail) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,'A_TREND','USDJPY','SELL',1,now,now+9999,150,.01,100000,151,149.7,0,'{}')).lastrowid
        p.register(db,trade,.1)
        p.mark(db,key,{'USDJPY':replace(c,bid=149.69,ask=149.71)},'open',now+1)
        assert db.execute("SELECT armed FROM strategy_exit_trials WHERE variant='TR-20F'").fetchone()[0]==0
        p.mark(db,key,{'USDJPY':replace(c,bid=149.69,ask=149.7)},'open',now+2)
        assert db.execute("SELECT armed FROM strategy_exit_trials WHERE variant='TR-20F'").fetchone()[0]==1
        p.mark(db,key,{'USDJPY':replace(c,bid=149.69,ask=149.72)},'open',now+3)
        row=db.execute("SELECT exit,pnl,reason FROM strategy_exit_trials WHERE variant='TR-20F'").fetchone()
        assert row['exit']==pytest.approx(149.72) and row['pnl']==pytest.approx(280) and row['reason']=='TRAIL'

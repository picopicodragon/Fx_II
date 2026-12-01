import copy,json
from fxii.rollover_report import compare,read_report

T=1796162400
def fixture():
    p=dict(side='BUY',lots=.01,ranking=dict(operator_reference=dict(date='2026-12-01',basis='assume_daily',pairs={'USDJPY':dict(buy='135',sell='-140')})))
    o=dict(id=2,ticket=70146279,created=T-3600,status='acknowledged',account=123,server='RakutenSecurities-Demo',symbol='USDJPY',payload=json.dumps(p))
    a=dict(account=123,server=o['server'],currency='JPY',balance=5000000,pairs={'USDJPY':dict(positions=[dict(ticket=o['ticket'],side='BUY',lots=.01,swap=0)],history=[],quote=dict(contract_size=100000,point=.001,swap_type=0,swap_long=.86,swap_short=-1.48))},balance_adjustments=[['123','1','1','5000000','6','']])
    b=copy.deepcopy(a);b['balance']+=13;b['balance_adjustments'].append(['123','2','2','13','6','Swap'])
    return o,a,b

def rows(a,b):return [dict(at=T-60,data=json.dumps(a)),dict(at=T+60,data=json.dumps(b))]

def test_matching_adjustment_not_attribution():
    o,a,b=fixture();x=compare(o,rows(a,b),T)
    assert x['status']=='REVIEW_REQUIRED' and x['balance_delta_jpy']=='13'
    assert x['new_adjustment_total_jpy']=='13' and x['order_swap_delta_jpy']=='0'
    assert not x['settlement_verified'] and not x['production_approved']
    assert [v['rounded_jpy'] for v in x['scenarios']]==[0,2,13,40]

def test_no_crossing_no_claim():
    o,a,b=fixture()
    assert compare(o,rows(a,b)[:1],T)['status']=='INSUFFICIENT_BRACKETING_EVIDENCE'
    b['pairs']['USDJPY']['positions']=[]
    assert compare(o,rows(a,b),T)['status']=='TICKET_NOT_OBSERVED_ON_BOTH_SIDES'

def test_history_discontinuity():
    o,a,b=fixture();b['balance_adjustments']=[];b['balance']=a['balance']
    assert compare(o,rows(a,b),T)['history_discontinuity']

def test_order_swap_is_separate():
    o,a,b=fixture();b['pairs']['USDJPY']['positions'][0]['swap']=13
    x=compare(o,rows(a,b),T)
    assert x['order_swap_delta_jpy']=='13' and x['new_adjustment_total_jpy']=='13'

def test_db_read_only(tmp_path):
    import sqlite3
    p=tmp_path/'db.sqlite';o,a,b=fixture()
    with sqlite3.connect(p) as db:
        db.execute('CREATE TABLE demo_transport(id,action,ticket,created,status,account,server,symbol,payload)')
        db.execute('INSERT INTO demo_transport VALUES(?,?,?,?,?,?,?,?,?)',(o['id'],'OPEN',o['ticket'],o['created'],o['status'],o['account'],o['server'],o['symbol'],o['payload']))
        db.execute('CREATE TABLE demo_settlement_evidence(account,server,order_id,at,data)')
        db.executemany('INSERT INTO demo_settlement_evidence VALUES(?,?,?,?,?)',[(o['account'],o['server'],o['id'],x['at'],x['data']) for x in rows(a,b)])
    original=p.read_bytes()
    assert read_report(p,2,T)['status']=='REVIEW_REQUIRED'
    assert p.read_bytes()==original

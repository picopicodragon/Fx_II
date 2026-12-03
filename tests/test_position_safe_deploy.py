from copy import deepcopy
import json,time
import pytest
from fxii.position_safe_deploy import position_map,reconcile,check_database,check_wire
from fxii.demo_transport import SYMBOLS

def example():
    pairs={s:dict(quote=dict(bid=150,ask=150.005,quote_age_seconds=1,epoch=10000),positions=[],history=[]) for s in SYMBOLS}
    p=dict(ticket=7,symbol='AUDUSD',magic=260112,side='SELL',lots=.02,price=.6634,sl=.66517,tp=.66078,opened=9000)
    pairs['AUDUSD'].update(quote=dict(bid=.663,ask=.6631,quote_age_seconds=1,epoch=10000),positions=[p])
    sample=dict(pairs=pairs)
    base=dict(schema='position_safe_v1',account=123,server='RakutenSecurities-Demo',currency='JPY',executor_version='1.020',observed_utc='2026-12-03T00:00:00+00:00',positions=[p],history={s:[] for s in SYMBOLS},broker_epochs={s:10000 for s in SYMBOLS},executor_orders=1)
    return sample,base

def test_matching_position_and_account_count():
    s,b=example()
    assert list(position_map(s,1))==[7]
    for count in (0,2):
        with pytest.raises(ValueError):position_map(s,count)
    for field,val in [('sl',0),('tp',0),('sl',.662),('magic',1),('lots',0)]:
        bad=deepcopy(s);bad['pairs']['AUDUSD']['positions'][0][field]=val
        with pytest.raises(ValueError):position_map(bad,1)

def test_retained_or_exact_closed_history():
    s,b=example();a=deepcopy(b)
    assert reconcile(b,a)['retained']==[7]
    a['positions']=[];a['executor_orders']=0;a['broker_epochs']['AUDUSD']=10100
    with pytest.raises(ValueError):reconcile(b,a)
    a['history']['AUDUSD']=[['7','SELL','0.02','0.6634','0.66078','10','0','0','9000','10010','260112','AUDUSD']]
    assert reconcile(b,a)['closed_history_matched']==[7]
    a['history']['AUDUSD'][0][2]='0.01'
    with pytest.raises(ValueError):reconcile(b,a)

def test_reject_changed_positions_and_identity():
    _,b=example()
    for k,v in [('sl',.6652),('tp',.66),('ticket',8),('lots',.01)]:
        a=deepcopy(b);a['positions'][0][k]=v
        with pytest.raises(ValueError):reconcile(b,a)
    a=deepcopy(b);a['account']=456
    with pytest.raises(ValueError):reconcile(b,a)

def test_readonly_database_and_expired_wire(system,tmp_path):
    store,_,_=system
    with store.connect() as db:
        path=db.execute('PRAGMA database_list').fetchone()[2]
    from pathlib import Path
    path=Path(path)
    check_database(path)
    store.set('demo_mode_v1','auto')
    with pytest.raises(ValueError):check_database(path)
    store.set('demo_mode_v1','off')
    with store.connect() as db:
        db.execute("INSERT INTO commands(at,kind,payload,status) VALUES(?,?,?,?)",(time.time(),'CLOSE','{}','pending'))
    with pytest.raises(ValueError):check_database(path)
    root=tmp_path/'wire';(root/'demo_v040').mkdir(parents=True);now=time.time()
    check_wire(root,now)
    (root/'demo_v040'/'arm.txt').write_text('test')
    with pytest.raises(ValueError):check_wire(root,now)
    (root/'demo_v040'/'arm.txt').unlink()
    wire=['0']*15;wire[14]=str(int(now)-1)
    (root/'demo_v040'/'command.csv').write_text('|'.join(wire))
    check_wire(root,now)
    wire[14]=str(int(now)+60);(root/'demo_v040'/'command.csv').write_text('|'.join(wire))
    with pytest.raises(ValueError):check_wire(root,now)

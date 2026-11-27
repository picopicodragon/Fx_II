import json,time
from dataclasses import replace
from types import SimpleNamespace
from fxii.store import Store
from fxii.execution_plan import Contract,Limits,plan
from fxii.execution_journal import prepare
from fxii.paper_broker import fill,mark,report
from fxii.broker_evidence import MarkQuote
from fxii.windows_sensors import parse

def test_exit_without_margin(tmp_path):
    db=Store(tmp_path/'db.sqlite3')
    c=Contract('USDJPY',159.30,159.305,100000,.001,100,.01,20,.01,1,1,1,640000,0)
    p=plan(c,Limits(150000,5000000,150000,150000,150000),'BUY',.1,3,.8,'BUY',1,1,'open',demo=True,margin_verified=True,consistent=True)
    i=prepare(db,123,'Demo',1,p,demo=True)
    assert fill(db,i,c,account=123,server='Demo',demo=True)
    q=MarkQuote(dict(symbol='USDJPY',bid=158.9,ask=158.905,contract_size=100000,age_seconds=1,quote_age_seconds=1,tick_price_size=.001,tick_value=100,demo=1,currency='JPY'))
    assert mark(db,q,account=123,server='Demo',demo=True)[0]['reason']=='SL'

def test_storage_unknown():
    x=parse(json.dumps([dict(FriendlyName='SSD',Temperature=60,Wear=0),dict(Temperature=0)]))
    assert x['ssd_temp_c']==60
    assert x['storage_devices'][0]['wear']==0
    assert x['storage_devices'][1]['temperature'] is None
    assert x['storage_devices'][0]['power_on_hours'] is None

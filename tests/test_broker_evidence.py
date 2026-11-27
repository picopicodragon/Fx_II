import time
from types import SimpleNamespace
import pytest
from fxii.broker_evidence import margin

def test_margin(tmp_path):
    now=int(time.time())
    b=SimpleNamespace(path=tmp_path)
    q=dict(account=123,server='Demo',symbol='USDJPY',demo=1,min_lot=.01)
    p=tmp_path/'margin.csv'
    p.write_text(f'123|Demo|USDJPY|{now}|JPY|0.01|5000000|4993600|4993600|0|0|0|25|640000\n')
    assert margin(b,q)['per_lot_jpy']==640000
    with pytest.raises(ValueError):margin(b,dict(q,account=124))
    with pytest.raises(ValueError):margin(b,q,now+60)
    p.write_text(f'123|Demo|USDJPY|{now}|JPY|0.01|5000000|4993600|4993600|0|0|1|25|640000\n')
    with pytest.raises(ValueError):margin(b,q)

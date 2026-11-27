from types import SimpleNamespace
import time
from fxii.store import Store
from fxii.demo_transport import evidence,status,stop

def test_preflight(tmp_path):
    e=SimpleNamespace(store=Store(tmp_path/'x.db'),bridge=SimpleNamespace(path=tmp_path))
    p=tmp_path/'demo_v040';p.mkdir()
    (p/'executor.csv').write_text(f'123|RakutenSecurities-Demo|{int(time.time())}|0|0|0|1.000|JPY\n')
    q=dict(account=123,server='RakutenSecurities-Demo',demo=1,currency='JPY',age_seconds=1)
    assert evidence(e,q)['connected']
    assert not status(e,q)['execution_enabled']
    assert not status(e,dict(q,demo=0))['executor']['connected']
    e.store.set('comparison_enabled_v1','true')
    stop(e)
    assert e.store.get('comparison_enabled_v1')=='false'
    assert not (p/'command.csv').exists()

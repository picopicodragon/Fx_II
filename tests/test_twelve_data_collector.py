import json
from datetime import datetime,timezone
from fxii.twelve_data_collector import collect,parse_bar
import pytest

CLOSE=1796086800//3600*3600
CFG=dict(symbol='USD/MXN',exchange='',full_hour_confirmed=True)
def payload():
    return dict(status='ok',meta=dict(symbol='USD/MXN',interval='1h'),values=[
        dict(datetime=datetime.fromtimestamp(CLOSE-3600,timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),open='18',high='19',low='17',close='18.2'),
        dict(datetime=datetime.fromtimestamp(CLOSE,timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),open='19',high='20',low='18',close='19.5')])
def env(path):
    return dict(FXII_EXTERNAL_INDEX_PERMISSION='1',FXII_TWELVE_DATA_PERMISSION='1',TWELVE_DATA_API_KEY='test_key_not_real',FXII_EXTERNAL_INDEX_FILE=str(path),FXII_TWELVE_DATA_MAP=json.dumps({'USDMXN':CFG}))

def test_permission_no_network(tmp_path):
    e=env(tmp_path/'index.json');e.pop('FXII_TWELVE_DATA_PERMISSION')
    assert not collect(e,lambda:CLOSE+90,lambda *a:pytest.fail('Network'))['network_requested']

def test_previous_closed_hour_not_live_bar(tmp_path):
    p=tmp_path/'index.json';e=env(p)
    x=collect(e,lambda:CLOSE+90,lambda *a:payload())
    assert x['accepted']==1 and x['calls']==1
    assert json.loads(p.read_text())[0]['value']==18.2
    assert not collect(e,lambda:CLOSE+120,lambda *a:pytest.fail('Retry'))['network_requested']
    assert 'test_key_not_real' not in p.read_text()

def test_wrong_instrument_and_current_only():
    p=payload();p['meta']['symbol']='EUR/USD'
    with pytest.raises(ValueError):parse_bar('USDMXN',CFG,p,CLOSE)
    p=payload();p['values'].pop(0)
    with pytest.raises(ValueError):parse_bar('USDMXN',CFG,p,CLOSE)

def test_late_and_outside_window(tmp_path):
    p=tmp_path/'index.json';e=env(p)
    assert not collect(e,lambda:CLOSE+300,lambda *a:pytest.fail('Network'))['network_requested']
    times=iter([CLOSE+90,CLOSE+90,CLOSE+295])
    assert collect(e,lambda:next(times),lambda *a:payload())['accepted']==0
    assert not p.exists()

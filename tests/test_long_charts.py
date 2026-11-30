import os,time
from datetime import datetime,timezone
import pytest
from fxii.bridge import CHART_FRAMES,STATE_FIELDS
from fxii.monitor import FRAMES

@pytest.mark.parametrize('symbol',['USDJPY','MXNJPY','AUDJPY','AUDUSD'])
def test_long_chart_api(system,symbol):
    from fastapi.testclient import TestClient
    from fxii import webapp
    from fxii.multi_engine import MultiEngine
    store,b,s=system
    folder=b.path
    if symbol!='USDJPY':
        folder=b.path/'observe'/symbol;folder.mkdir(parents=True)
        bid={'MXNJPY':8.1,'AUDJPY':100.,'AUDUSD':.66}[symbol]
        q=dict(s,symbol=symbol,bid=bid,ask=bid+(.00005 if symbol=='AUDUSD' else .005),trade_allowed=0)
        if symbol=='AUDUSD':q.update(digits=5,point=.00001,tick_price_size=.00001,tick_size=.00001,tick_value=150)
        (folder/'state.csv').write_text('|'.join(str(q[k]) for k in STATE_FIELDS)+'\n')
        (folder/'positions.csv').write_text('')
    for tf in ('W1','MN1'):
        times=[int(datetime(2019+i//12,1+i%12,1,tzinfo=timezone.utc).timestamp()) for i in range(70)] if tf=='MN1' else [int(time.time())-(70-i)*604800 for i in range(70)]
        (folder/f'bars_{tf}.csv').write_text('\n'.join(f'{t}|1|1.2|.9|1.1|100' for t in times)+'\n')
    old=webapp.engine;webapp.engine=MultiEngine(store,b)
    try:
        c=TestClient(webapp.app,base_url='http://127.0.0.1:8765')
        h={'X-FXII-Token':c.get('/api/bootstrap').json()['token']}
        r=c.get('/api/research?symbol='+symbol,headers=h)
        assert r.status_code==200
        d=r.json();assert d['feed_ready']
        assert set(d['charts'])==set(CHART_FRAMES)
        for tf in ('W1','MN1'):
            assert len(d['charts'][tf]['bars'])==70
            assert d['charts'][tf]['metrics'] is not None
            assert len(d['charts'][tf]['series'])==70
        assert 'W1' not in FRAMES and 'MN1' not in FRAMES
        (folder/'bars_W1.csv').unlink()
        os.utime(folder/'bars_MN1.csv',(time.time()-300,time.time()-300))
        d=c.get('/api/research?symbol='+symbol,headers=h).json()
        assert d['feed_ready']
        for tf in ('W1','MN1'):assert d['charts'][tf]['bars']==[]
    finally:webapp.engine=old

def test_month_not_minute(system):
    _,b,_=system
    with pytest.raises(ValueError):b.bars('M1')
    assert b.bars('MN1')==[]

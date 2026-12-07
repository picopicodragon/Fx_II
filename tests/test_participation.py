import pytest
from fxii import participation as flow, participation_collect as collector


def test_closed_tick_baseline():
    bars=[dict(t=t,v=8 if t==20 else 10) for t in range(22)]
    assert flow.tick_activity(bars,20)==dict(count=8,ratio=.8)
    assert flow.tick_activity(bars[:3],2)['ratio'] is None


def test_final_futures_only():
    body='FINAL Mon, Dec 07, 2026\n'
    for name in collector.PRODUCTS:
        body+=name+' FUTURES 100 10 110 234 - 15 50 60\n'
    assert collector.bulletin(body)[0]==('CME','JPY','2026-12-07',110,234,-15,None)
    for broken in [body.replace('FINAL','PRELIMINARY'),body.replace('110','130')]:
        with pytest.raises(ValueError):
            collector.bulletin(broken)


def test_dates_direction_and_rules():
    def leg(p,day):
        return dict(COT=dict(net_share=p,day=day,fresh=True),CME=dict(volume_ratio=.9,oi_change=5,day=day,fresh=True))
    data=dict(JPY=leg(.25,'a'),AUD=leg(.04,'a'))
    pair=flow.pair_inputs('AUDJPY',data,dict(count=10,ratio=1))
    assert pair['cot']==pytest.approx(-.21)
    assert flow.assessment('A_TREND','BUY',pair)['status']=='veto'
    assert flow.assessment('C_REVERSAL','BUY',pair)['status']=='pass'
    assert flow.pair_inputs('USDJPY',data,None)['cot']==-.25
    data['AUD']=leg(.04,'b')
    assert flow.pair_inputs('AUDJPY',data,None)['cot'] is None
    assert flow.assessment('G_FUND','BUY',flow.pair_inputs('MXNJPY',data,None))['status']=='partial'


def test_first_observation_and_staleness(monkeypatch,tmp_path):
    monkeypatch.setenv('FXII_HOME',str(tmp_path))
    rows=[('CME','JPY','2026-12-01',10,100,1,None)]
    monkeypatch.setattr(collector,'futures',lambda:rows)
    monkeypatch.setattr(collector,'cot',lambda:[])
    from datetime import datetime,timezone
    now=datetime(2026,12,2,tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(collector.time,'time',lambda:now)
    assert collector.main()==0
    assert flow.observations(now-1)=={}
    assert flow.observations(now)['JPY']['CME']['fresh']
    rows[0]=('CME','JPY','2026-12-01',20,105,1,None)
    assert collector.main()==0
    later=flow.observations(now+6*86400)['JPY']['CME']
    assert later['volume']==10 and not later['fresh']

def test_licensed_futures_import(monkeypatch,tmp_path):
    monkeypatch.setenv('FXII_HOME',str(tmp_path))
    path=tmp_path/'cme-fx-final.csv'
    path.write_text('trade_date,product,volume,open_interest,oi_change,status\n2026-12-01,6M,120,340,-20,final\n')
    assert collector.licensed_csv()==[('CME','MXN','2026-12-01',120,340,-20,None)]
    path.write_text(path.read_text().replace('final','preliminary'))
    with pytest.raises(ValueError):
        collector.licensed_csv()

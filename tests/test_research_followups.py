import math,random,os
from datetime import datetime,timezone
from fxii import strategy_research as r,economic_calendar as c

def test_long_horizon_overlap_is_not_independent():
    rng=random.Random(123)
    a={0:100.};b={0:100.};xs=[rng.uniform(-.002,.002) for _ in range(250)]
    for i in range(1,len(xs)):
        a[i*3600]=a[(i-1)*3600]*math.exp(xs[i])
        b[i*3600]=b[(i-1)*3600]*math.exp(xs[i-1]*.7)
    x=r.forecast('T',{'T':b,'X':a},1)
    assert x['usable'] and x['nonoverlap_count']==x['test_count']
    assert x['holdout_mae_bp']<x['train_mean_baseline_mae_bp']
    y=r.forecast('T',{'T':b,'X':a},4)
    assert y['nonoverlap_count']<y['test_count']
    assert not y['usable'] if y['nonoverlap_count']<20 else True

def test_calendar_local_fallback_permission(system,monkeypatch,tmp_path):
    import urllib.error
    store,_,_=system
    now=datetime(2026,12,1,tzinfo=timezone.utc).timestamp()
    p=tmp_path/'bls.ics';p.write_text('BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20261202T133000Z\nSUMMARY:Employment\nEND:VEVENT\nEND:VCALENDAR\n')
    os.utime(p,(now-10,now-10))
    monkeypatch.setenv('FXII_BLS_ICS_FILE',str(p))
    monkeypatch.delenv('FXII_BLS_ICS_PERMISSION',raising=False)
    class Fail:
        def open(self,*a,**kw):raise urllib.error.HTTPError(c.URL,403,'Forbidden',{},None)
    monkeypatch.setattr(c.urllib.request,'build_opener',lambda *a:Fail())
    assert c.local_calendar(now) is None
    monkeypatch.setenv('FXII_BLS_ICS_PERMISSION','1')
    x=c.update(store,now)
    assert x['source']=='operator_supplied_BLS_ICS' and x['http_status']==403
    assert len(c.upcoming(store,now)['events'])==1
    assert c.upcoming(store,now+86400)['stale']

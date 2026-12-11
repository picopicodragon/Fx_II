"""Read-only operational telemetry; never infer process traffic from host counters."""
from datetime import datetime, timedelta, timezone
import math
JST=timezone(timedelta(hours=9))

def traffic(rows,now):
    periods={'day':0,'week':0,'month':0}
    today=datetime.fromtimestamp(now,JST).date()
    starts={'day':today,'week':today-timedelta(days=today.weekday()),'month':today.replace(day=1)}
    out={k:dict(tx_bytes=0,rx_bytes=0,covered_seconds=0) for k in periods}
    for r in rows:
        t=r.get('at');dt=r.get('network_interval_seconds');tx=r.get('network_tx_bps');rx=r.get('network_rx_bps')
        if any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in (t,dt,tx,rx)) or not 0<dt<=180 or min(tx,rx)<0:continue
        for k,start in starts.items():
            boundary=datetime.combine(start,datetime.min.time(),JST).timestamp()
            seconds=max(0,min(dt,t-boundary,now-(t-dt)))
            out[k]['tx_bytes']+=tx*seconds/8;out[k]['rx_bytes']+=rx*seconds/8;out[k]['covered_seconds']+=seconds
    return dict(scope='PC total; measured intervals only',periods=out,fxii_bytes=None,mt4_bytes=None,provider_bytes=None)

"""Read-only dashboard calculations; no trading decisions."""
import calendar
from .fundamental import next_slot
from datetime import datetime
from zoneinfo import ZoneInfo
JST=ZoneInfo('Asia/Tokyo')

def budget_view(rows,now):
    days=calendar.monthrange(now.year,now.month)[1]
    elapsed=max(1,now.day-1+(now.hour*3600+now.minute*60+now.second)/86400)
    used=sum(r['jpy'] for r in rows)
    recent=[r for r in rows if 0<=(now.date()-datetime.fromisoformat(r['day']).date()).days<7]
    active_days=len({r['day'] for r in recent})
    rate=sum(r['jpy'] for r in recent)/active_days if active_days else None
    return {'daily':rows,'month_end_estimate':round(used/elapsed*days,2),'elapsed_days':elapsed,'recent_active_day_rate':rate,'recent_active_day_count':active_days,'active_day_scenario_estimate':round(used+rate*max(0,days-now.day),2) if rate is not None else None}

def next_fundamental(now):
    return next_slot(now)

def swap_view(carry,days):
    if not carry.get('verified'):return carry
    return dict(carry,days=days,buy_period=carry['buy_per_lot_day']*days,sell_period=carry['sell_per_lot_day']*days)

def broker_offset(server_epoch,utc_epoch):
    # Only fresh paired observations; round tick latency to nearest 15 minutes.
    delta=server_epoch-utc_epoch
    rounded=round(delta/900)*900
    return rounded if abs(delta-rounded)<=120 and -43200<=rounded<=50400 else None

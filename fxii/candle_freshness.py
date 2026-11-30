"""Closed candle freshness in broker time; permit only verified scheduled weekend gaps."""
import time
from .market import session

def weekend_gap(last_open,seconds,broker_now,offset,now):
    if seconds not in (14400,86400) or offset not in (7200,10800):
        return False
    if abs(broker_now-offset-now)>120 or last_open%seconds:
        return False
    if not 3*seconds<broker_now-last_open<=4*86400:
        return False
    current_open=broker_now//seconds*seconds
    start=last_open+seconds
    # Every completed missing candle must lie entirely inside the expected weekend.
    # The currently forming candle is deliberately not part of this check.
    if start>=current_open or (current_open-start)%seconds:
        return False
    return all(session(t-offset) in ('weekend','preopen') for t in range(start,current_open,60))

def fresh(bridge,quote,bars,seconds):
    if len(bars)<65:return False
    age=quote['epoch']-bars[-1]['t']
    if seconds<=age<=3*seconds:return True
    if age<=3*seconds or quote.get('demo')!=1 or quote.get('server')!='RakutenSecurities-Demo' or quote.get('quote_age_seconds',999)>120:return False
    if seconds not in (14400,86400):return False
    offset=bridge.clock_offset(quote['account'])
    return weekend_gap(bars[-1]['t'],seconds,quote['epoch'],offset,time.time())

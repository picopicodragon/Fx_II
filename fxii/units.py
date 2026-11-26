"""USDJPY/JPY contract arithmetic; never infer tick units from MODE_TICKSIZE."""
import math

def finite(s,key,positive=False):
    v=s.get(key)
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or (positive and v<=0):
        raise ValueError('Invalid or missing '+key)
    return v

SYMBOLS=('USDJPY','MXNJPY','AUDJPY')

def contract(s):
    if s.get('symbol') not in SYMBOLS or s.get('currency')!='JPY':
        raise ValueError('Only approved JPY pairs with JPY account are supported')
    size=finite(s,'contract_size',True)
    point=finite(s,'point',True)
    tick=finite(s,'tick_price_size',True)
    tv=finite(s,'tick_value',True)
    if s['symbol']=='USDJPY' and (not math.isclose(size,100000,rel_tol=1e-8) or not math.isclose(point,.001,rel_tol=1e-8)):
        raise ValueError('Unexpected Rakuten USDJPY contract or point')
    if s['symbol']!='USDJPY' and (not 1000<=size<=1000000 or not math.isclose(point,.001,rel_tol=1e-8)):
        raise ValueError('Unexpected JPY contract or point; inspect broker specification')
    if tick<point or not math.isclose(tick/point,round(tick/point),rel_tol=1e-7):
        raise ValueError('Invalid price tick size')
    if not math.isclose(tv,tick*size,rel_tol=.01,abs_tol=.01):
        raise ValueError('Tick value inconsistent with contract size')
    return size,point

def price_loss_per_lot(s,distance):
    size,_=contract(s)
    if not math.isfinite(distance) or distance<=0:raise ValueError('Invalid price distance')
    return distance*size

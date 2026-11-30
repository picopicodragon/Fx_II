"""Rakuten public swap feed: diagnostics only, never a settlement confirmation."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import json, math, os, re, time
from urllib.request import Request, build_opener, HTTPRedirectHandler

URL = 'https://www.rakuten-sec.co.jp/web/fx/RateData/SwapData.dat'
IDS = {'1': ('USDJPY','JPY'), '44': ('MXNJPY','JPY'),
       '4': ('AUDJPY','JPY'), '13': ('AUDUSD','USD')}
JST = timezone(timedelta(hours=9))
KEY = 'official_swap_audit_v1'
POLL_SECONDS = 900
MAX_CACHE_SECONDS = 1800
MAX_BYTES = 65536

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('Unexpected redirect')

def parse(raw, now):
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Invalid feed size')
    rows = raw.strip().splitlines()
    if len(rows) < 6 or rows[1].strip() != '0':
        raise ValueError('Unexpected feed header')
    stamp = datetime.strptime(rows[0].strip(), '%Y/%m/%d %H:%M:%S').replace(tzinfo=JST)
    current = datetime.fromtimestamp(now, JST)
    if stamp.date() != current.date() or not -60 <= now-stamp.timestamp() <= 86400:
        raise ValueError('Feed date/time outside provisional same-day window')
    result = {}
    seen = set()
    for line in rows[2:]:
        fields = line.split('\t')
        if len(fields) != 4 or not re.fullmatch(r'[0-9]+', fields[0]):
            raise ValueError('Unexpected feed row')
        ident, sell, buy, day = fields
        if ident in seen: raise ValueError('Duplicate feed ID')
        seen.add(ident)
        if ident not in IDS: continue
        symbol, currency = IDS[ident]
        if day != stamp.strftime('%Y%m%d'):
            raise ValueError('Inconsistent target row date')
        pattern = r'[+-]?\d{1,6}' if currency == 'JPY' else r'[+-]?\d{1,4}(?:\.\d{1,2})?'
        if not all(re.fullmatch(pattern, v) for v in (buy,sell)):
            raise ValueError('Unexpected native amount')
        if max(abs(Decimal(buy)),abs(Decimal(sell))) > (10000 if currency == 'JPY' else 100):
            raise ValueError('Native amount outside engineering bound')
        result[symbol] = dict(currency=currency,units=10000,buy=buy,sell=sell)
    if set(result) != {v[0] for v in IDS.values()}:
        raise ValueError('Incomplete target feed')
    return dict(source_url=URL,feed_timestamp_jst_assumed=stamp.isoformat(),
                pairs=result,settlement_verified=False,production_approved=False)

def authorized():
    # The linked Rakuten data policy requires explicit permission. An environment
    # flag records operator attestation; it does not itself grant permission.
    return os.environ.get('FXII_OFFICIAL_SWAP_PERMISSION') == '1'

def fetch_raw():
    if not authorized(): raise PermissionError('Explicit Rakuten permission not recorded; network disabled')
    req = Request(URL, headers={'User-Agent':'Fx_II public swap audit/1','Accept':'text/plain'})
    with build_opener(NoRedirect()).open(req, timeout=8) as r:
        if r.geturl() != URL: raise ValueError('Unexpected source URL')
        raw = r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError('Feed too large')
    return raw.decode('utf-8-sig')

def refresh(store, now=None, fetch=fetch_raw):
    """Disabled by default. Explicit opt-in only after terms are confirmed."""
    if not authorized() or os.environ.get('FXII_OFFICIAL_SWAP_POLL') != '1': return
    now=time.time() if now is None else now
    try:
        prior=json.loads(store.get(KEY,'{}'))
        if 0 <= now-prior.get('attempt',0)<POLL_SECONDS: return
    except (ValueError,TypeError,AttributeError): pass
    state={'attempt':now}
    try:
        raw=fetch()
        parse(raw,now)
        state.update(raw=raw,observed=now)
    except (ValueError,OSError,UnicodeError) as exc:
        state['error']=type(exc).__name__
    store.set(KEY,json.dumps(state,allow_nan=False))

def cached(store, now=None):
    now=time.time() if now is None else now
    try:
        if not authorized() or os.environ.get('FXII_OFFICIAL_SWAP_POLL') != '1':
            return None
        state=json.loads(store.get(KEY,'{}'))
        if not 0 <= now-state['observed'] <= MAX_CACHE_SECONDS: return None
        return parse(state['raw'],now)
    except (KeyError,TypeError,ValueError,OverflowError):
        return None

def compare(snapshot, symbol, quote, primary):
    """Native amount per 10k, plus indicative JPY cash per lot. No day multiplier."""
    if not snapshot or not quote:
        return dict(status='UNAVAILABLE',settlement_verified=False)
    try:
        row=snapshot['pairs'][symbol]
        if quote['swap_type'] != 0: raise ValueError('Unsupported MT4 swap type')
        point=Decimal(str(quote['point']))
        size=Decimal(str(quote['contract_size']))
        if point != (Decimal('.00001') if symbol=='AUDUSD' else Decimal('.001')) or size != 100000:
            raise ValueError('Unexpected contract metadata')
        raw=[Decimal(str(quote[k]))*point*10000 for k in ('swap_long','swap_short')]
        public=[Decimal(row[k]) for k in ('buy','sell')]
        if not all(v.is_finite() for v in raw+public): raise ValueError('Invalid amount')
        # Exact native comparison; do not silently correct or substitute MT4 rates.
        status='MATCH' if raw==public and any(public) else 'MISMATCH' if raw!=public else 'ZERO_UNVERIFIED'
        out=dict(status=status,currency=row['currency'],units=10000,
                 official_buy=float(public[0]),official_sell=float(public[1]),
                 mt4_buy=float(raw[0]),mt4_sell=float(raw[1]),
                 feed_timestamp_jst_assumed=snapshot['feed_timestamp_jst_assumed'],
                 settlement_verified=False,production_approved=False)
        if row['currency']=='USD':
            if not primary or primary.get('quote_age_seconds',999)>120 or primary.get('age_seconds',999)>35:
                return dict(out,conversion='UNAVAILABLE')
            bid,ask=(Decimal(str(primary[k])) for k in ('bid','ask'))
            if not all(v.is_finite() for v in (bid,ask)) or not 0<bid<ask:
                return dict(out,conversion='UNAVAILABLE')
            public=[v*(bid if v>=0 else ask) for v in public]
        out.update(official_buy_jpy_per_lot=float(public[0]*size/10000),
                   official_sell_jpy_per_lot=float(public[1]*size/10000))
        return out
    except (ValueError,KeyError,TypeError,ArithmeticError):
        return dict(status='UNAVAILABLE',settlement_verified=False)

def decorate(pair, snapshot, primary):
    """Retain raw evidence, never present mismatched data as verified carry."""
    raw=pair.get('carry',{})
    pair['mt4_carry']=raw
    pair['official_swap']=compare(snapshot,pair['symbol'],pair.get('quote'),primary)
    # While rollover amount and day basis are unverified, exclude this source
    # from new automated entries. Keep quote/candle readiness independent.
    pair['carry']={'verified':False,'reason':'Official swap audit only; settlement/day basis unverified',
                   'settlement_verified':False,'production_approved':False}
    pair.setdefault('swap_diagnostic',{})['audit_blocked']=True
    return pair

def main():
    from .bridge import Bridge
    from .portfolio import Observer,inspect
    from .broker_evidence import AUDUSDObserver,inspect_audusd
    if not authorized():
        print(json.dumps({'status':'PERMISSION_REQUIRED','production_approved':False,'network_requested':False}))
        return 2
    now=time.time()
    snapshot=parse(fetch_raw(),now)
    bridge=Bridge()
    primary=bridge.snapshot()
    if not primary: raise ValueError('Primary bridge unavailable')
    pairs=[inspect(bridge,primary['account'],primary['server'])]
    for s in ('MXNJPY','AUDJPY'):
        pairs.append(inspect(Observer(s,bridge.path/'observe'/s),primary['account'],primary['server']))
    pairs.append(inspect_audusd(AUDUSDObserver(bridge.path/'observe'/'AUDUSD'),primary))
    report=dict(source=snapshot,comparison={p['symbol']:decorate(p,snapshot,primary)['official_swap'] for p in pairs})
    print(json.dumps(report,indent=2,allow_nan=False))
    return 0 if all(v['status'] in ('MATCH','MISMATCH','ZERO_UNVERIFIED') for v in report['comparison'].values()) else 2

if __name__=='__main__':
    raise SystemExit(main())

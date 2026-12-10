"""Point-in-time participation evidence for prospective paper entries."""
import math
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from statistics import median

from .config import home


def tick_activity(bars, origin):
    window = sorted((b for b in bars if b['t'] <= origin), key=lambda b: b['t'])[-21:]
    if not window or window[-1]['t'] != origin:
        return None
    counts = [b.get('v') for b in window]
    valid = lambda n: type(n) in (int, float) and math.isfinite(n) and n >= 0 and int(n) == n
    if not valid(counts[-1]):
        return None
    base = median(counts[:-1]) if len(counts) == 21 and all(map(valid, counts[:-1])) else 0
    return dict(count=int(counts[-1]), ratio=counts[-1]/base if base > 0 else None)


def observations(now):
    path = home() / 'participation.sqlite3'
    result = {}
    if not path.is_file():
        return result
    today = datetime.fromtimestamp(now, timezone.utc).date()
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.25)) as db:
            db.row_factory = sqlite3.Row
            for kind, ttl in [('CME', 5), ('COT', 14)]:
                for currency in ('JPY', 'MXN', 'AUD'):
                    rows = db.execute('SELECT * FROM measurement WHERE kind=? AND currency=? AND seen<=? AND day<=? ORDER BY day DESC LIMIT 21',
                                      (kind, currency, now, today.isoformat())).fetchall()
                    if not rows:
                        continue
                    r = dict(rows[0])
                    age = (today - datetime.fromisoformat(r['day']).date()).days
                    r['fresh'] = 0 <= age <= ttl
                    if kind == 'CME':
                        base = median(x['volume'] for x in rows[1:]) if len(rows) == 21 else 0
                        r['volume_ratio'] = r['volume']/base if base else None
                        r['volume_mean_5'] = sum(x['volume'] for x in rows[:5])/5 if len(rows)>=5 else None
                        r['volume_mean_20'] = sum(x['volume'] for x in rows[:20])/20 if len(rows)>=20 else None
                        previous=r['oi']-r['oi_change'] if r['oi_change'] is not None else None
                        r['oi_change_pct']=100*r['oi_change']/previous if previous and previous>0 else None
                    result.setdefault(currency, {})[kind] = r
    except (sqlite3.Error, ValueError):
        return {}
    return result


def pair_inputs(symbol, data, tick):
    base, quote = symbol[:3], symbol[3:]
    legs = {c: data.get(c, {}) for c in (base, quote) if c != 'USD'}
    def values(kind, field):
        items = [leg.get(kind, {}) for leg in legs.values()]
        return [v[field] for v in items] if all(v.get('fresh') and v.get(field) is not None for v in items) and len({v['day'] for v in items}) == 1 else []
    volumes = values('CME', 'volume_ratio')
    changes = values('CME', 'oi_change')
    positions = values('COT', 'net_share')
    pressure = sum(v*(1 if c == base else -1) for c,v in zip(legs,positions)) if positions else None
    return dict(tick=tick, currencies=list(legs), volume_ratio=min(volumes) if volumes else None,
                oi_expanding=all(n > 0 for n in changes) if changes else None, cot=pressure)


RULES = {
    'A_TREND': ('active', 'participation', 'expanding', 'aligned'), 'B_LEAD': ('active', 'participation', 'expanding'),
    'C_REVERSAL': ('active', 'crowded'), 'D_CARRY': ('quiet', 'aligned'),
    'E_ROLLOVER': ('quiet',), 'F_PULLBACK': ('active', 'participation', 'expanding'),
    'G_FUND': ('aligned',), 'H_TECH': ('active', 'participation', 'expanding'),
    'I_HORIZON': ('active', 'aligned'), 'J_DIVERGENCE': ('crowded',),
    'K_PROPAGATION': ('active', 'participation', 'expanding'),
}


def assessment(strategy, side, inputs):
    t = (inputs['tick'] or {}).get('ratio')
    v, oi, cot = (inputs[k] for k in ('volume_ratio','oi_expanding','cot'))
    directional = None if cot is None else cot * (1 if side == 'BUY' else -1)
    checks = dict(active=None if t is None else t >= .8,
                  quiet=None if t is None else t <= 1.5,
                  participation=None if v is None else v >= .8,
                  expanding=oi,
                  aligned=None if directional is None else directional >= -.10,
                  crowded=None if directional is None else directional <= -.10)
    rules = {k: checks[k] for k in RULES.get(strategy, ())}
    status = 'veto' if False in rules.values() else 'partial' if not rules or None in rules.values() else 'pass'
    return dict(policy='participation_v1', source_strategy=strategy, status=status, checks=rules)

"""Hourly Windows task. Only finalized CME daily figures and published TFF rows."""
import csv
import io
import json
import re
import sqlite3
import time
from contextlib import closing
from datetime import date
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import home

CME = 'https://www.cmegroup.com/daily_bulletin/current/Section01B_Summary_Volume_And_Open_Interest_FX_Futures_And_Options.pdf'
CODES = {'097741': 'JPY', '095741': 'MXN', '232741': 'AUD'}
PRODUCTS = {'JY JAPANESE YEN': 'JPY', 'MP MEXICAN PESO': 'MXN', 'AD AUSTRALIAN DLR': 'AUD'}
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def download(url):
    with urlopen(Request(url, headers={'User-Agent':'Fx-II-research/1.0'}), timeout=25) as response:
        body = response.read(5000001)
    if len(body) > 5000000:
        raise ValueError('Oversized response')
    return body


def bulletin(text,partial=False):
    text = '\n'.join(' '.join(line.split()) for line in text.splitlines())
    if 'PRELIMINARY' in text or not re.search(r'\bFINAL\b', text):
        raise ValueError('Awaiting final CME bulletin')
    stamp = re.search(r'\b('+'|'.join(MONTHS)+r') (\d{1,2}), (\d{4})', text)
    if not stamp:
        raise ValueError('Missing CME trade date')
    month, day, year = stamp.groups()
    day = date(int(year), MONTHS.index(month)+1, int(day)).isoformat()
    result = []
    for prefix, currency in PRODUCTS.items():
        # Read combined volume and OI immediately before the signed daily OI change.
        match = re.search(r'^'+prefix+r' FUTURES?\s+([\d, R]+?)\s+([+-])\s*([\d,]+)(?:\s|$)', text, re.M)
        if not match:
            if partial:continue
            raise ValueError('Unrecognized CME row for '+currency)
        nums = [int(s.replace(',', '')) for s in re.findall(r'[\d,]+', match[1])]
        if len(nums) < 3 or sum(nums[:-2]) != nums[-2]:
            if partial:continue
            raise ValueError('Invalid combined CME volume')
        result.append(('CME',currency,day,nums[-2],nums[-1],int(match[2]+match[3].replace(',','')),None))
    if not result:raise ValueError('No valid CME rows')
    return result


def futures():
    from pypdf import PdfReader
    local = home() / 'cme-fx-final.pdf'
    try:
        body = download(CME)
        return bulletin('\n'.join(p.extract_text(extraction_mode='layout') for p in PdfReader(io.BytesIO(body)).pages),partial=True)
    except Exception:
        if not local.is_file():
            raise
        return bulletin('\n'.join(p.extract_text(extraction_mode='layout') for p in PdfReader(local).pages),partial=True)


def licensed_csv():
    """Optional product totals exported by the operator's authorized data provider."""
    path = home() / 'cme-fx-final.csv'
    if not path.is_file():
        return []
    results = []
    with path.open(encoding='utf-8-sig', newline='') as file:
        for row in csv.DictReader(file):
            currency = {'6J':'JPY','6A':'AUD','6M':'MXN'}[row['product']]
            day = date.fromisoformat(row['trade_date']).isoformat()
            volume, oi, change = (int(row[k]) for k in ('volume','open_interest','oi_change'))
            if min(volume, oi, oi-change) < 0 or row['status'] != 'final':
                raise ValueError('Invalid final futures record')
            results.append(('CME',currency,day,volume,oi,change,None))
    return results


def cot():
    query = urlencode({'$where':"cftc_contract_market_code in ('097741','095741','232741')",
                       '$order':'report_date_as_yyyy_mm_dd DESC', '$limit':18})
    rows = json.loads(download('https://publicreporting.cftc.gov/resource/gpe5-46if.json?'+query))
    result = []
    for r in rows:
        day = date.fromisoformat(r['report_date_as_yyyy_mm_dd'][:10]).isoformat()
        oi, longs, shorts = (int(r[k]) for k in ('open_interest_all','lev_money_positions_long','lev_money_positions_short'))
        if oi <= 0 or not (0 <= longs <= oi and 0 <= shorts <= oi):
            raise ValueError('Invalid COT positions')
        result.append(('COT',CODES[r['cftc_contract_market_code']],day,None,oi,None,(longs-shorts)/oi))
    if not result:
        raise ValueError('Empty COT response')
    return result


def main():
    home().mkdir(parents=True, exist_ok=True)
    failures = 0
    with closing(sqlite3.connect(home()/'participation.sqlite3')) as db:
        db.execute('CREATE TABLE IF NOT EXISTS measurement(kind TEXT,currency TEXT,day TEXT,volume INTEGER,oi INTEGER,oi_change INTEGER,net_share REAL,seen REAL,PRIMARY KEY(kind,currency,day))')
        db.execute('CREATE TABLE IF NOT EXISTS provider_status(provider TEXT PRIMARY KEY,at REAL,status TEXT,detail TEXT)')
        for provider in (licensed_csv, futures, cot):
            try:
                rows = provider()
                seen = time.time()
                with db:
                    db.executemany('INSERT OR IGNORE INTO measurement VALUES(?,?,?,?,?,?,?,?)', [(*r,seen) for r in rows])
                    db.execute('INSERT OR REPLACE INTO provider_status VALUES(?,?,?,?)',(provider.__name__,seen,'received' if rows else 'empty',json.dumps({'currencies':sorted({r[1] for r in rows}), 'rows':len(rows),'latest_trade_date':max((r[2] for r in rows),default=None)})))
                print(provider.__name__, 'received', len(rows))
            except Exception as exc:
                print(provider.__name__, type(exc).__name__, str(exc))
                with db:db.execute('INSERT OR REPLACE INTO provider_status VALUES(?,?,?,?)',(provider.__name__,time.time(),'failed',type(exc).__name__+' '+str(getattr(exc,'code',''))))
                failures += 1
    return int(failures > 0)


if __name__ == '__main__':
    raise SystemExit(main())

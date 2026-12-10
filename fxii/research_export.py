"""Optional DuckDB/Parquet export of account-independent bars, read-only source."""
import argparse
import sqlite3
from pathlib import Path
from contextlib import closing
from .config import home

def export(source,target):
    import duckdb
    import pandas as pd
    source=Path(source);target=Path(target)
    if target.exists():raise FileExistsError(target)
    with closing(sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        data=pd.read_sql_query('SELECT * FROM bars ORDER BY source,symbol,frame,broker_time',db)
    with duckdb.connect(':memory:') as db:
        db.register('market_bars',data)
        db.execute('COPY market_bars TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[str(target)])
    return len(data)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('target',type=Path);args=p.parse_args()
    print(export(home()/'market-research.sqlite3',args.target))

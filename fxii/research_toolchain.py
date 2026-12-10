"""Optional local analytical tools, separate from live policy and AI spend."""
import argparse
import json
import math
from contextlib import closing
from pathlib import Path
import sqlite3
from .config import home

def run(source,output):
    import numpy as np
    import pandas as pd
    import polars as pl
    import duckdb
    import ruptures
    import optuna
    import quantstats as qs
    from sklearn.preprocessing import StandardScaler
    from sklearn.cluster import KMeans
    from hmmlearn.hmm import GaussianHMM
    from backtesting import Backtest, Strategy
    import alphalens
    with closing(sqlite3.connect(Path(source).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        data=pd.read_sql_query("SELECT * FROM bars WHERE frame='H1' ORDER BY symbol,broker_time",db)
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    # no overwrite of original research data
    parquet=output/'h1.parquet'
    if parquet.exists():raise FileExistsError(parquet)
    pl.from_pandas(data).write_parquet(parquet)
    with duckdb.connect(':memory:') as db:
        counts=db.execute("SELECT symbol,count(*) FROM read_parquet(?) GROUP BY symbol",[str(parquet)]).fetchall()
    result={'counts':counts,'execution_enabled':False,'symbols':{}}
    factors=[]
    for symbol,frame in data.groupby('symbol'):
        frame=frame.sort_values('broker_time').reset_index(drop=True)
        if len(frame)<300:continue
        # Use only contiguous hourly segment, avoid crossing unknown time gaps.
        grp=frame.broker_time.diff().ne(3600).cumsum()
        frame=max((g for _,g in frame.groupby(grp)),key=len).copy()
        if len(frame)<100:continue
        ret=frame.c.pct_change().dropna().to_numpy()
        cut=int(len(ret)*.7)
        x=np.column_stack([ret,np.abs(ret)])
        scaler=StandardScaler().fit(x[:cut]);z=scaler.transform(x)
        cluster=KMeans(n_clusters=3,n_init=10,random_state=42).fit(z[:cut])
        hmm=GaussianHMM(n_components=3,random_state=42,n_iter=100).fit(z[:cut])
        # Batch HMM/ruptures are descriptive training-only, not live signals.
        breaks=ruptures.Pelt(model='l2').fit(z[:cut]).predict(pen=10)
        def objective(trial):
            n=trial.suggest_int('window',5,30)
            c=frame.c.iloc[:cut].reset_index(drop=True)
            sig=(c>c.rolling(n).mean()).astype(int)*2-1
            return float((sig.shift(1)*c.pct_change()-sig.diff().abs().fillna(0)*.0003).dropna().mean())
        study=optuna.create_study(direction='maximize',sampler=optuna.samplers.TPESampler(seed=42));study.optimize(objective,n_trials=20)
        n=study.best_params['window']
        class Test(Strategy):
            def init(self):self.sma=self.I(lambda x:pd.Series(x).rolling(n).mean().to_numpy(),self.data.Close)
            def next(self):
                if self.data.Close[-1]>self.sma[-1] and not self.position.is_long:self.position.close();self.buy()
                elif self.data.Close[-1]<self.sma[-1] and not self.position.is_short:self.position.close();self.sell()
        ohlc=frame.iloc[cut+1:].rename(columns={'o':'Open','h':'High','l':'Low','c':'Close','v':'Volume'})
        ohlc.index=pd.to_datetime(ohlc.broker_time,unit='s',utc=True)
        bt=Backtest(ohlc[['Open','High','Low','Close','Volume']],Test,cash=100000,commission=.0003,exclusive_orders=True).run()
        factor=frame.c.pct_change(5).iloc[cut+1:-1].to_numpy();future=frame.c.pct_change().shift(-1).iloc[cut+1:-1].to_numpy()
        idx=pd.MultiIndex.from_arrays([pd.to_datetime(frame.broker_time.iloc[cut+1:-1],unit='s',utc=True),[symbol]*len(factor)],names=['date','asset'])
        fd=pd.DataFrame({'factor':factor,'1D':future},index=idx).dropna()
        factors.append(fd)
        ic=float('nan')
        sr=qs.stats.sharpe(pd.Series(ret[cut:],index=pd.to_datetime(frame.broker_time.iloc[cut+1:],unit='s',utc=True)),periods=1)
        def finite(v):return float(v) if math.isfinite(float(v)) else None
        result['symbols'][symbol]={'cluster_holdout_counts':np.bincount(cluster.predict(z[cut:]),minlength=3).tolist(),'hmm_training_states':np.bincount(hmm.predict(z[:cut]),minlength=3).tolist(),'training_breaks':breaks,'window':n,'backtest_return_pct':finite(bt['Return [%]']),'factor_ic':None,'underlying_unannualized_sharpe':finite(sr),'scope':'descriptive; not promotion; factor IC single asset may be undefined'}
    if factors:
        fd=pd.concat(factors).sort_index()
        fd=fd[fd.groupby(level='date')['factor'].transform('size')>=3]
        if len(fd):
            ic=alphalens.performance.factor_information_coefficient(fd)['1D'].dropna()
            result['cross_sectional_ic']=float(ic.mean()) if len(ic) else None
    (output/'summary.json').write_text(json.dumps(result,allow_nan=False),encoding='utf-8')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output');a=p.parse_args()
    print(json.dumps(run(home()/'market-research.sqlite3',a.output)))

import time
from pathlib import Path
import pytest
from fxii.config import bootstrap
from fxii.store import Store
from fxii.bridge import Bridge, STATE_FIELDS


@pytest.fixture(autouse=True)
def isolated_notification_environment(monkeypatch):
    # Never let workstation credentials alter test behavior or send real mail.
    for key in ('LINE_ACCESS_TOKEN','LINE_USER_ID','LINE_URL','GMAIL_ENABLED',
                'GMAIL_USER','GMAIL_TO','GMAIL_APP_PASSWORD','GMAIL_SMTP_HOST','GMAIL_SMTP_PORT','FXII_LINE_EXPECTED_BOT_ID'):
        monkeypatch.delenv(key,raising=False)


@pytest.fixture
def system(tmp_path, monkeypatch):
    home=tmp_path/'home'; bridge=tmp_path/'shared'
    monkeypatch.setenv('FXII_HOME',str(home))
    monkeypatch.setenv('FXII_BRIDGE_DIR',str(bridge))
    bootstrap()
    store=Store(home/'test.sqlite3')
    b=Bridge(bridge)
    state=dict(epoch=int(time.time()),account=123456,demo=1,server='RakutenSecurities-Demo',symbol='USDJPY',
               digits=3,point=.001,bid=150.000,ask=150.015,tick_value=100,tick_size=.001,contract_size=100000,tick_price_size=.001,margin_currency='JPY',
               lot_step=.01,min_lot=.01,max_lot=30,stop_level=25,swap_long=4,swap_short=-9,
               swap_type=0,balance=2_000_000,equity=2_000_000,free_margin=1_000_000,trade_allowed=1,
               quote_epoch=2,magic=260112,currency='JPY')
    (bridge/'state.csv').write_text('|'.join(str(state[k]) for k in STATE_FIELDS)+'\n',encoding='utf-8')
    (bridge/'positions.csv').write_text('',encoding='utf-8')
    for tf in ('H1','H4','D1'):
        dt={'H1':3600,'H4':4*3600,'D1':24*3600}[tf]
        # broker server seconds; last candle closed one timeframe before simulated current time
        rows=[]
        for i in range(110):
            tm=state['epoch']-(110-i)*dt
            c=149.0+i*.010
            rows.append(f'{tm}|{c:.5f}|{c+.030:.5f}|{c-.030:.5f}|{c+.008:.5f}|300')
        (bridge/f'bars_{tf}.csv').write_text('\n'.join(rows)+'\n',encoding='utf-8')
    return store,b,state

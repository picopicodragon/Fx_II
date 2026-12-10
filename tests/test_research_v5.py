import tempfile
import unittest
from contextlib import closing
from fxii import research_v5 as v
from fxii.economic_calendar import bea_events

class V5Tests(unittest.TestCase):
    def test_archive_idempotent_and_invalid(self):
        with tempfile.TemporaryDirectory() as root, closing(v.connect(root)) as db:
            bar=dict(t=100,o=1,h=2,l=.5,c=1.5,v=12)
            for _ in range(2):v.ingest_bars(db,'RakutenSecurities-Demo','USDJPY','H1',[bar],10000)
            self.assertEqual(db.execute('select count(*) from bars').fetchone()[0],1)
            with self.assertRaises(ValueError):v.ingest_bars(db,'RakutenSecurities-Demo','USDJPY','H1',[dict(bar,h=.1)],10000)
    def test_regime_and_conflict(self):
        f=dict(adx=25,trend=1,talib_atr_bp=21,technical=1,fundamental=-1,timesfm_bp=-2)
        self.assertEqual(v.regime(f),('up','high'))
        self.assertEqual(v.directions(f)['agreement'],0)
        self.assertEqual(v.directions(f)['timesfm'],-1)
    def test_statistics(self):
        self.assertEqual(v.stats([2,-1,3])['drawdown_bp'],1)
        self.assertIsNone(v.stats([])['mean_bp'])
    def test_bea_timezone(self):
        data={'GDP':{'release_dates':['2026-12-10T12:00:00+00:00','2026-12-10T12:00:00','2026-12-10T12:00:00+00:00']}}
        from datetime import datetime
        now=datetime.fromisoformat('2026-12-10T00:00:00+00:00').timestamp()
        self.assertEqual(len(bea_events(data,now)),1)

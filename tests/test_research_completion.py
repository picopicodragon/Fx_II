import unittest
from fxii.research_completion import evaluate,exit_variants
class TestCompletion(unittest.TestCase):
    def test_exit(self):
        p=[(1,101),(2,102),(3,100)]
        r=exit_variants(p,100,'BUY',99,105)
        self.assertEqual(r['breakeven'],-1)
        self.assertEqual(len(r),5)
    def test_no_early_calibration(self):
        f=dict(technical=1,fundamental=-1,trend=1,adx=25,talib_atr_bp=21,timesfm_bp=1)
        self.assertEqual(evaluate([dict(symbol='USDJPY',at=1,features=f,buy=1,sell=-1)]),[])
    def test_calibration(self):
        f=dict(technical=1,fundamental=-1,trend=1,adx=25,talib_atr_bp=21,timesfm_bp=1)
        r=evaluate([dict(symbol='USDJPY',at=i*7200,features=f,buy=1,sell=-1) for i in range(32)])
        self.assertEqual(next(x for x in r if x['method']=='calibrated')['n'],2)

    def test_research_m1_namespace(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from fxii.bridge import Bridge
        from fxii.research_v5 import collect, connect
        from types import SimpleNamespace
        from contextlib import closing
        with TemporaryDirectory() as directory:
            bridge = Bridge(directory)
            with self.assertRaises(ValueError):
                bridge.bars('M1')
            self.assertEqual(bridge.bars('MN1'), [])
            snapshot = dict(account=1, server='RakutenSecurities-Demo', symbol='USDJPY', age_seconds=0, quote_age_seconds=0)
            bridge.snapshot = lambda: snapshot
            engine = SimpleNamespace(bridges=lambda: {'USDJPY': bridge})
            collect(directory, engine, snapshot, 1000)
            with closing(connect(directory)) as db:
                self.assertEqual(db.execute("SELECT status FROM feed_status WHERE frame='M1'").fetchone()[0], 'empty')
            (Path(directory)/'bars_research_M1.csv').write_text('900|1|1.2|0.9|1.1|100\n')
            self.assertEqual(len(bridge.bars('research_M1')), 1)
            collect(directory, engine, snapshot, 1000)
            with closing(connect(directory)) as db:
                self.assertEqual(db.execute("SELECT status FROM feed_status WHERE frame='M1'").fetchone()[0], 'received')
                self.assertEqual(db.execute("SELECT count(*) FROM bars WHERE frame='M1'").fetchone()[0], 1)

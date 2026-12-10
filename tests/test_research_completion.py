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

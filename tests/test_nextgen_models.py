import tempfile,time,unittest
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
from fxii import nextgen_models as m
from fxii import nextgen_research as r

class TestModels(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'nextgen-research.sqlite3'
        self.key=(42,'demo')
        self.now=int(time.time()//3600)*3600+10
        self.seq=[dict(t=i*3600,o=100+i*.01,h=100.1+i*.01,l=99.9+i*.01,c=100+i*.01) for i in range(150)]
        self.bars={'USDJPY':(self.now-10,self.seq)}
    def test_config_and_quota(self):
        self.assertFalse(m.cfg(self.path)['enabled'])
        m.configure(self.path,'example-project','US',m.MODELS[0],True)
        c=m.cfg(self.path)
        with r.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            self.assertIsNotNone(m.reserve(db,self.key,self.now,c)[0])
            self.assertIsNone(m.reserve(db,(43,'other'),self.now,c)[0])
            self.assertEqual(m.counts(db,self.now),(1,1))
    def test_parse_and_duplicate(self):
        base=self.seq[-1]['c']
        row=dict(symbol='USDJPY',forecast_timestamp=datetime.fromtimestamp(129*3600,timezone.utc),
                 forecast_value=base+.01,prediction_interval_lower_bound=base-1,prediction_interval_upper_bound=base+1,ai_forecast_status='')
        self.assertIn('USDJPY',m.parse([row],self.bars))
        self.assertEqual(m.parse([row,row],self.bars),{})
        self.assertEqual(m.parse([dict(row,ai_forecast_status='error')],self.bars),{})
        self.assertEqual(m.parse([dict(row,forecast_value=float('nan'))],self.bars),{})
    def test_prepare_settle_and_matched_metrics(self):
        m.configure(self.path,'example-project','US',m.MODELS[0],True)
        base=self.seq[-1]['c']
        row=dict(symbol='USDJPY',forecast_timestamp=datetime.fromtimestamp(129*3600,timezone.utc),
                 forecast_value=base+.01,prediction_interval_lower_bound=base-1,prediction_interval_upper_bound=base+1,ai_forecast_status='')
        with patch.object(m,'closed_bars',return_value=self.bars),patch.object(m,'technical',return_value={'talib_rsi':62}),patch.object(m,'cloud',return_value=([row],0)) as cloud,patch.object(m.time,'time',return_value=self.now):
            out=m.prepare(self.path,None,None,self.key,self.now)
            self.assertIn('timesfm_bp',out['USDJPY'])
            m.prepare(self.path,None,None,self.key,self.now)
            cloud.assert_called_once()
        with r.connect(self.path) as db,patch.object(r,'quote',return_value={'bid':base,'ask':base+.02}):
            m.settle(db,None,self.key,self.now+3720)
            x=m.summary(db,self.key,self.path)['metrics'][0]
            self.assertEqual(x['n'],1);self.assertAlmostEqual(x['mae'],0,places=8)
            self.assertGreater(x['zero_mae'],0);self.assertEqual(x['coverage'],1)
    def test_seed_and_missing(self):
        with r.connect(self.path) as db:
            r.seed(db,self.key,self.now);r.seed_models(db,self.key,self.now);r.seed_models(db,self.key,self.now)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM rules').fetchone()[0],112)
        self.assertIsNone(r.features({},'USDJPY')['talib_rsi'])
        self.assertEqual(r.features({},'USDJPY',{'talib_rsi':60})['talib_rsi'],60)
    def test_talib_actual(self):
        import talib
        result=m.technical(self.seq)
        self.assertEqual(len(result),7)
        self.assertTrue(all(v is not None for v in result.values()))
        self.assertAlmostEqual(result['talib_rsi'],100)

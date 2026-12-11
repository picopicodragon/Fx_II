import tempfile,time,unittest,json,os,sys
from unittest.mock import MagicMock
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
from fxii import nextgen_models as m
from fxii import nextgen_research as r

class TestModels(unittest.TestCase):
    def setUp(self):
        self.project_patch=patch.object(m,'project_id',return_value='example-project')
        self.project_patch.start()
        self.addCleanup(self.project_patch.stop)
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'nextgen-research.sqlite3'
        self.key=(42,'demo')
        self.now=int(time.time()//3600)*3600+10
        self.seq=[dict(t=i*3600,o=100+i*.01,h=100.1+i*.01,l=99.9+i*.01,c=100+i*.01) for i in range(150)]
        self.bars={'USDJPY':(self.now-10,self.seq)}
    def test_config_and_quota(self):
        self.assertFalse(m.cfg(self.path)['enabled'])
        m.configure(self.path,'US',m.MODELS[0],True)
        c=m.cfg(self.path)
        with r.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            self.assertIsNotNone(m.reserve(db,self.key,self.now,c)[0])
            self.assertIsNone(m.reserve(db,(43,'other'),self.now,c)[0])
            self.assertEqual(m.counts(db,self.now),(1,1))
    def test_cloud_budget_separate(self):
        m.configure(self.path,'US',m.MODELS[0],True)
        with r.connect(self.path) as db,patch.object(m,'CLOUD_MONTHLY_BUDGET_JPY',2.5):
            c=m.cfg(self.path)
            self.assertIsNotNone(m.reserve(db,self.key,self.now,c)[0])
            self.assertEqual(m.reserve(db,self.key,self.now+3600,c),(None,'Google Cloud budget reached'))
            self.assertEqual(m.counts(db,self.now),(1,1))
            with patch.object(m.time,'time',return_value=self.now):
                x=m.summary(db,self.key,self.path)
            self.assertEqual(x['cloud_reserved_jpy'],2.5)
            self.assertEqual(x['cloud_remaining_jpy'],0)
            self.assertIsNone(x['cloud_actual_jpy'])

    def test_legacy_config_uses_environment_not_json(self):
        p=self.path.with_name('nextgen-models.json')
        p.write_text(json.dumps(dict(enabled=True,project='old-project',location='US',model=m.MODELS[0])),encoding='utf-8')
        original=p.read_bytes()
        self.assertEqual(m.cfg(self.path)['project'],'example-project')
        self.assertEqual(p.read_bytes(),original)
        with patch.object(m,'project_id',return_value='new-project'):
            self.assertEqual(m.cfg(self.path)['project'],'new-project')
        with patch.object(m,'project_id',return_value=None):
            c=m.cfg(self.path)
            self.assertFalse(c['enabled'])
            self.assertNotIn('project',c)
            self.assertIn(m.PROJECT_ENV,c['status'])
            with self.assertRaises(ValueError):m.configure(self.path,'US',m.MODELS[0],True)
            self.assertEqual(p.read_bytes(),original)
            m.configure(self.path,'US',m.MODELS[0],False)
        self.assertNotIn('project',json.loads(p.read_text(encoding='utf-8')))
        self.assertFalse(m.cfg(self.path)['enabled'])

    def test_windows_user_registry_over_inherited_environment(self):
        self.project_patch.stop()
        registry=MagicMock()
        registry.HKEY_CURRENT_USER=1;registry.KEY_READ=2
        registry.REG_SZ=1;registry.REG_EXPAND_SZ=2
        registry.QueryValueEx.return_value=('current-project',1)
        with patch.dict(sys.modules,{'winreg':registry}),patch.object(m.sys,'platform','win32'),patch.dict(os.environ,{m.PROJECT_ENV:'stale-project'}):
            self.assertEqual(m.project_id(),'current-project')
            registry.OpenKey.assert_called_with(1,'Environment',0,2)
            registry.QueryValueEx.return_value=('INVALID',1)
            self.assertIsNone(m.project_id())
            registry.QueryValueEx.side_effect=FileNotFoundError()
            self.assertIsNone(m.project_id())

    def test_nonwindows_environment_validation(self):
        self.project_patch.stop()
        with patch.object(m.sys,'platform','linux'),patch.dict(os.environ,{m.PROJECT_ENV:'valid-project'}):
            self.assertEqual(m.project_id(),'valid-project')
            os.environ[m.PROJECT_ENV]='INVALID'
            self.assertIsNone(m.project_id())
            del os.environ[m.PROJECT_ENV]
            self.assertIsNone(m.project_id())

    def test_missing_project_never_calls_cloud(self):
        m.configure(self.path,'US',m.MODELS[0],True)
        p=self.path.with_name('nextgen-models.json')
        self.assertNotIn('project',json.loads(p.read_text(encoding='utf-8')))
        with patch.object(m,'project_id',return_value=None),patch.object(m,'closed_bars',return_value=self.bars),patch.object(m,'technical',return_value={'talib_rsi':62}),patch.object(m,'cloud') as cloud:
            out=m.prepare(self.path,None,None,self.key,self.now)
            self.assertEqual(out['USDJPY']['talib_rsi'],62)
            cloud.assert_not_called()
        with r.connect(self.path) as db:
            self.assertEqual(m.counts(db,self.now),(0,0))

    def test_parse_and_duplicate(self):
        base=self.seq[-1]['c']
        row=dict(symbol='USDJPY',forecast_timestamp=datetime.fromtimestamp(129*3600,timezone.utc),
                 forecast_value=base+.01,prediction_interval_lower_bound=base-1,prediction_interval_upper_bound=base+1,ai_forecast_status='')
        self.assertIn('USDJPY',m.parse([row],self.bars))
        self.assertEqual(m.parse([row,row],self.bars),{})
        self.assertEqual(m.parse([dict(row,ai_forecast_status='error')],self.bars),{})
        self.assertEqual(m.parse([dict(row,forecast_value=float('nan'))],self.bars),{})
    def test_prepare_settle_and_matched_metrics(self):
        m.configure(self.path,'US',m.MODELS[0],True)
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
    def test_h4_return_target(self):
        m.configure(self.path,'US',m.MODELS[0],True)
        row=dict(symbol='USDJPY__return4',forecast_timestamp=datetime.fromtimestamp(132*3600,timezone.utc),
                 forecast_value=20,prediction_interval_lower_bound=-10,prediction_interval_upper_bound=40,ai_forecast_status='')
        with patch.object(m,'closed_bars',return_value=self.bars),patch.object(m,'technical',return_value={}),patch.object(m,'cloud',return_value=([row],0)),patch.object(m.time,'time',return_value=self.now):
            m.prepare(self.path,None,None,self.key,self.now)
        with r.connect(self.path) as db:
            x=db.execute('SELECT * FROM model_forecasts').fetchone()
            self.assertEqual(x['model'],m.MODELS[0]+' / return / 4h')
            self.assertEqual(x['target']-x['origin'],14400)
            self.assertAlmostEqual(x['predicted']/x['base'],1.002)
    def test_seed_and_missing(self):
        with r.connect(self.path) as db:
            r.seed(db,self.key,self.now);r.seed_models(db,self.key,self.now);r.seed_models(db,self.key,self.now)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM rules').fetchone()[0],116)
            rows=db.execute("SELECT feature,side,op,threshold,horizon,strategy FROM rules WHERE feature IN ('timesfm_h4_bp','timesfm3_h4_bp')").fetchall()
            self.assertEqual({tuple(x) for x in rows},{
                (feature,side,op,threshold,4,'I_HORIZON')
                for feature in ('timesfm_h4_bp','timesfm3_h4_bp')
                for side,op,threshold in [('BUY','ge',5),('SELL','le',-5)]})
        self.assertIsNone(r.features({},'USDJPY')['talib_rsi'])
        self.assertEqual(r.features({},'USDJPY',{'talib_rsi':60})['talib_rsi'],60)
    def test_talib_actual(self):
        import talib
        result=m.technical(self.seq)
        self.assertEqual(len(result),7)
        self.assertTrue(all(v is not None for v in result.values()))
        self.assertAlmostEqual(result['talib_rsi'],100)


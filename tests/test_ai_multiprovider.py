import unittest, tempfile, os
from pathlib import Path
from unittest.mock import patch
from fxii import ai_multiprovider as m

class FreeAITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'ai.sqlite3'
        self.env=patch.dict(os.environ,{'GROQ_API_KEY':'test','FXII_GROQ_FREE_VERIFIED':'1','FXII_GROQ_DAY_CALLS':'2'},clear=True)
        self.env.start()
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()
    def test_reservation_and_dedup(self):
        c=m.config('groq')
        self.assertTrue(m.reserve(self.path,c,'technical','s','a',100,1000))
        self.assertIsNone(m.reserve(self.path,c,'technical','s','a',100,1001))
        self.assertTrue(m.reserve(self.path,c,'technical','s','b',100,1002))
        self.assertIsNone(m.reserve(self.path,c,'technical','s','c',100,1003))
    def test_zero_default(self):
        self.assertFalse(m.config('gemini')['enabled'])
        self.assertEqual(m.safe_features({'adx':10,'pm_score':1}),{})
        with patch.dict(os.environ,{'FXII_FREE_MARKET_FEATURES_APPROVED':'1'}):
            self.assertEqual(m.safe_features({'adx':10,'pm_score':1,'account':123}),{'adx':10})
    def test_adapter_and_report(self):
        def fake(url,body,headers):
            self.assertEqual(url,'https://api.groq.com/openai/v1/chat/completions')
            self.assertNotIn('tools',body)
            return {'choices':[{'message':{'content':'{"direction":"HOLD","confidence":0.5}'}}]}
        self.assertEqual(m.call(self.path,'groq','technical','scope',{'task':'test'},m.prediction,1000,fake)['direction'],'HOLD')
        r=m.report(self.path,1001)
        self.assertEqual(r['providers'][0]['calls'],1)
        self.assertFalse(r['execution_enabled'])
    def test_invalid_response(self):
        with self.assertRaises(ValueError):m.prediction({'direction':'BUY','confidence':True})
        with self.assertRaises(ValueError):m.prediction({'direction':'BUY','confidence':1.1})
    def test_token_cap(self):
        c=m.config('groq')
        self.assertIsNone(m.reserve(self.path,c,'technical','s','a',6401,1000))
    def test_paired_no_unmatched(self):
        with m.connect(self.path) as db:
            for i in range(80):
                for provider,net in (('groq',1),('gemini',-1)):
                    db.execute('INSERT INTO predictions VALUES(?,?,?,?,?,?,?,?,?)',('scope','USDJPY',i,provider,provider,1,.5,1,net))
            db.execute('INSERT INTO predictions VALUES(?,?,?,?,?,?,?,?,?)',('other','USDJPY',999,'groq','groq',1,.5,1,100))
            result=m.paired_evaluation(db)[0]
            self.assertEqual(result['n'],80)
            self.assertEqual(result['holdout_delta_bp'],2)
    def test_openrouter_requires_free(self):
        with patch.dict(os.environ,{'OPENROUTER_API_KEY':'test','FXII_OPENROUTER_FREE_VERIFIED':'1','FXII_OPENROUTER_MODEL':'paid','FXII_OPENROUTER_ROUTE':'route','FXII_OPENROUTER_FAMILY':'other'}):
            self.assertFalse(m.config('openrouter')['enabled'])
if __name__=='__main__':unittest.main()

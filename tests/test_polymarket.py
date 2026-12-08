import unittest
import tempfile
import json
from pathlib import Path
from fxii import polymarket as p

class TestPM(unittest.TestCase):
    def test_default_no_network(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(p.collect(d,lambda *a: self.fail('network')),'permission unconfirmed')
            self.assertEqual(p.snapshot(d,100)['budget_jpy'],0)
    def test_classifier(self):
        self.assertEqual(p.classify('Will the Fed cut interest rates in December?'),('USD',-1))
        self.assertIsNone(p.classify('Will the Fed not cut interest rates?'))
        self.assertIsNone(p.classify('Will the Fed cut rates by 25 bps?'))
    def test_book(self):
        b=dict(timestamp='100000',bids=[{'price':'.45','size':'10'}],asks=[{'price':'.49','size':'10'}])
        self.assertAlmostEqual(p.book(b,100000)[1],.47)
        self.assertIsNone(p.book(b,101000))
        b['asks'][0]['price']='.8'
        self.assertIsNone(p.book(b,100000))
    def test_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'polymarket.json'
            f.write_text(json.dumps(dict(local_research=True,free_api_scope_confirmed=True,budget_jpy=0)))
            self.assertTrue(p.enabled(d))
            pm={'pairs':{'USDJPY':{'score':3,'risk':2,'coverage':2}}}
            self.assertEqual(p.ai_payload(pm,d),{})
            f.write_text(json.dumps(dict(local_research=True,free_api_scope_confirmed=True,budget_jpy=0,derived_ai_scope_confirmed=True)))
            self.assertEqual(p.ai_payload(pm,d)['USDJPY']['direction'],'up')
if __name__=='__main__':unittest.main()

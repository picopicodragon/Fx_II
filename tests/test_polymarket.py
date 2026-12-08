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
    def test_history_validation(self):
        self.assertEqual(p.history_points({'history':[{'t':10,'p':.2},{'t':20,'p':1.2},{'t':30,'p':.4},{'t':100,'p':.5}]},50,40),[(10,.2),(30,.4)])
    def test_macro_risk_only(self):
        self.assertEqual(p.macro_classify('Will US inflation exceed 3%?'),('USD',0,'inflation'))
        self.assertEqual(p.macro_classify('Will there be a ceasefire?'),('GLOBAL',0,'geopolitics'))
    def test_research_opt_in_not_external(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'polymarket.json').write_text(json.dumps(dict(local_research=True,public_research_opt_in=True,budget_jpy=0,derived_ai_scope_confirmed=True)))
            self.assertTrue(p.enabled(d))
            self.assertEqual(p.ai_payload({'pairs':{}},d),{})
    def test_metrics(self):
        m=p.performance([{'net_bp':4},{'net_bp':-2},{'net_bp':1}])
        self.assertEqual(m['drawdown'],2)
        self.assertEqual(m['profit_factor'],2.5)
if __name__=='__main__':unittest.main()

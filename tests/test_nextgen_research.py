import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from fxii.nextgen_research import (connect,seed,add_rule,capture,mature,report,evaluate,features,evolve,STRATEGIES)

KEY=(1,'RakutenSecurities-Demo')
NOW=1800000000
class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'r.sqlite';self.source=Path(self.tmp.name)/'prod.sqlite'
        with closing(sqlite3.connect(self.source)) as db, db:
            db.executescript('''
            CREATE TABLE strategy_cycles(account,server,at,data);
            CREATE TABLE ai_quality_quotes(account,server,symbol,at,bid,ask);
            CREATE TABLE strategy_trades(account,server,strategy,pnl,closed);
            ''')
            cycle={'market':'open','cross_fx':{'USDJPY':{'H1':{'change_pct':.12,'adx':25,'ema_direction':'UP'}}},
              'participation_inputs':{'USDJPY':{'tick':{'ratio':1.4},'volume_ratio':None,'oi_expanding':False,'cot':None}},
              'candidates':[{'strategy':'A_TREND','side':'BUY','symbol':'USDJPY','eligible':True}]}
            db.execute('INSERT INTO strategy_cycles VALUES(?,?,?,?)',(*KEY,NOW,json.dumps(cycle)))
            for t,b,a in [(NOW-1,150,150.01),(NOW,149,149.01),(NOW+1,150,150.01),(NOW+3601,151,151.01),(NOW+14401,151,151.01)]:
                db.execute('INSERT INTO ai_quality_quotes VALUES(?,?,?,?,?,?)',(*KEY,'USDJPY',t,b,a))
    def tearDown(self):self.tmp.cleanup()
    def test_prospective_and_isolated(self):
        original=self.source.read_bytes()
        with connect(self.path) as db,connect(self.source,True) as src:
            seed(db,KEY,NOW-1)
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT strategy) FROM rules WHERE strategy!='DISCOVERY'").fetchone()[0],12)
            self.assertEqual(capture(db,src,KEY,NOW),'observing')
            capture(db,src,KEY,NOW+1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM samples').fetchone()[0],1)
            mature(db,src,KEY,NOW+14521)
            row=db.execute("SELECT * FROM trials WHERE status='closed' AND side='BUY' LIMIT 1").fetchone()
            self.assertEqual(row['entry_at'],NOW+1)
            self.assertGreater(row['net_bp'],0);self.assertLess(row['stress_bp'],row['net_bp'])
        self.assertEqual(original,self.source.read_bytes())
        r=report(self.path,self.source,KEY)
        self.assertFalse(r['execution_enabled']);self.assertFalse(r['ai_enabled'])
        self.assertEqual(r['samples'],1)
        self.assertEqual(next(v for v in r['factors'] if v['symbol']=='USDJPY' and v['feature']=='cot')['n'],0)
    def test_rule_validation_and_future_creation(self):
        with connect(self.path) as db,connect(self.source,True) as src:
            for args in [('DISCOVERY','h1_bp','ge',float('nan'),'BUY',4),('DISCOVERY','__import__','ge',1,'BUY',4),('DISCOVERY','h1_bp','ge',5,'BUY',True)]:
                with self.assertRaises(ValueError):add_rule(db,KEY,NOW,'ai',*args)
            add_rule(db,KEY,NOW+1,'ai','DISCOVERY','h1_bp','ge',1,'BUY',4)
            capture(db,src,KEY,NOW)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM trials').fetchone()[0],0)
    def test_chronology_and_cost(self):
        rows=[]
        for d in range(60):
            for h in (0,4,8,12):
                rows.append(dict(status='closed',at=NOW+d*86400+h*3600,net_bp=2,stress_bp=1))
        result=evaluate(rows,NOW)
        self.assertEqual(result['status'],'research_candidate')
        self.assertLess(result['sign_p_adjusted'],.05)
        self.assertEqual(evaluate(rows[:8],NOW)['status'],'collecting')
        for r in rows:r['stress_bp']=-1
        self.assertEqual(evaluate(rows,NOW)['status'],'failed')
    def test_training_only_mutation(self):
        with connect(self.path) as db:
            seed(db,KEY,NOW)
            parent=dict(db.execute("SELECT * FROM rules WHERE feature='h1_bp' AND side='BUY'").fetchone())
            parent.update(train={'n':30,'stress':2},holdout={'n':30,'stress':-100})
            evolve(db,KEY,NOW+100,[parent]);evolve(db,KEY,NOW+101,[parent])
            r=db.execute("SELECT * FROM rules WHERE source='local_search'").fetchall()
            self.assertEqual(len(r),1);self.assertEqual(r[0]['created'],NOW+100)

class AIProposalTests(unittest.TestCase):
    def test_opt_in_budget_and_rule(self):
        from unittest.mock import patch
        from types import SimpleNamespace as NS
        from fxii.nextgen_ai import propose
        from fxii.nextgen_research import set_state,state
        from fxii.store import Store
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'research.sqlite';store=Store(Path(root)/'prod.sqlite')
            with connect(path) as db:
                seed(db,KEY,NOW);set_state(db,KEY,'ai_enabled',False)
                parent=dict(db.execute("SELECT * FROM rules WHERE feature='h1_bp' AND side='BUY'").fetchone())
            parent.update(train={'n':30,'stress':2})
            payload=dict(bull_case='positive',bear_case='risk',risk_case='uncertain',rules=[dict(strategy='DISCOVERY',feature='h1_bp',op='ge',threshold=7,side='BUY',horizon=4)])
            class Client:
                def __init__(self): self.count=0;self.responses=self
                def create(self,**kw):
                    self.count+=1
                    assert kw['store'] is False
                    assert 'holdout' not in json.loads(kw['input'])
                    return NS(status='completed',output_text=json.dumps(payload),usage=NS(input_tokens=100,output_tokens=100))
            client=Client()
            settings=NS(ai_quality_review_model='gpt-5.4-mini',max_input_chars=12000,fx_conversion_floor_usd_jpy=150,
                        api_cost_safety_factor=1.5,monthly_api_budget_jpy=3000)
            with patch('fxii.config.load_settings',return_value=settings):
                propose(path,store,{'bid':150},KEY,[parent],client,NOW)
                self.assertEqual(client.count,0)
                with connect(path) as db:set_state(db,KEY,'ai_enabled',True)
                propose(path,store,{'bid':150},KEY,[parent],client,NOW)
                propose(path,store,{'bid':150},KEY,[parent],client,NOW+50)
                self.assertEqual(client.count,1)
            with connect(path) as db:
                self.assertEqual(state(db,KEY,'proposal_status'),'completed')
                self.assertEqual(db.execute("SELECT COUNT(*) FROM rules WHERE source='ai'").fetchone()[0],1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM proposals").fetchone()[0],1)
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM ledger WHERE kind='nextgen_proposal' AND status='completed'").fetchone()[0],1)

if __name__=='__main__':unittest.main()

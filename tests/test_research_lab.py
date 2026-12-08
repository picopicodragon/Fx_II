import json, math, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace as NS
from fxii import research_lab as l
from fxii import nextgen_research as n
from fxii.nextgen_ai import validate_candidate
from fxii.store import Store

KEY=(1,'RakutenSecurities-Demo')
NOW=1800000000
class LabTests(unittest.TestCase):
    def test_dsr_and_autocorrelation(self):
        x=[1+math.sin(i*1.7)*.5 for i in range(100)]
        self.assertGreater(l.dsr(x,100,.1),.95)
        self.assertLessEqual(l.dsr(x,1000,.1),l.dsr(x,100,.1))
        self.assertIsNone(l.dsr([1]*100,100,.1))
        self.assertGreater(l.hac_t(x),3)
        self.assertGreater(l.bootstrap(x)[0],0)
        self.assertIsNone(l.hac_t(x[:4]))
    def test_no_future_and_fold_selection(self):
        now=NOW+120*l.DAY;end=int(now//l.DAY)*l.DAY-2*l.DAY
        rules=[dict(id='a',strategy='A_TREND',side='BUY',horizon=4,created=NOW),dict(id='future',strategy='A_TREND',side='BUY',horizon=4,created=now)]
        def row(t,v):return dict(at=t,exit_at=t+100,net_bp=v,stress_bp=v,status='closed')
        rec={'a':[row(end-i*l.DAY+j*3600,2) for i in range(85) for j in range(2)],'future':[row(end-i*l.DAY+j*3600,100) for i in range(85) for j in range(2)]}
        v=l.walk_forward(rec,rules,now)['A_TREND/BUY/4']
        self.assertEqual(v['completed'],6);self.assertTrue(all(f['rule']=='a' for f in v['folds']))
        self.assertEqual(l.cohort([row(10,2)],0,100),[])
    def test_registry_no_unsafe_promotion_and_capture(self):
        with tempfile.TemporaryDirectory() as d:
            with n.connect(Path(d)/'r.db') as db:
                n.seed(db,KEY,NOW);rules=n.rules_report(db,KEY)
                diag,records=l.all_diagnostics(db,KEY,rules,NOW)
                self.assertTrue(all(r['status']=='collecting' for r in diag))
                l.register(db,KEY,rules,diag,records,NOW)
                self.assertEqual(len(l.report(db,KEY)['registry']),24)
                self.assertTrue(all(v['execution_enabled'] is False for v in [l.report(db,KEY)]))
                self.assertGreater(len(l.report(db,KEY)['attempts']),0)
    def test_daily_cycle_empty(self):
        with tempfile.TemporaryDirectory() as d:
            with n.connect(Path(d)/'r.db') as db:
                n.seed(db,KEY,NOW)
                l.daily_cycle(db,db,KEY,n.rules_report(db,KEY),NOW,n.quote)
                l.daily_cycle(db,db,KEY,n.rules_report(db,KEY),NOW,n.quote)
                r=l.report(db,KEY)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM lab_reports').fetchone()[0],1)
                self.assertEqual(len(r['replay']),len(r['diagnostics']))
                self.assertFalse(r['execution_enabled'])
    def test_offline_archive_only(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'r.db';src=Path(d)/'prod.db';Store(src)
            with n.connect(path) as db:
                n.seed(db,KEY,NOW)
                n.seed(db,(2,'Other'),NOW)
            n.offline_cycle(path,src,NOW)
            with n.connect(path) as db:
                self.assertEqual(n.state(db,KEY,'status'),'offline: archived research only')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM lab_reports').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM samples').fetchone()[0],0)
    def test_review_budget_and_blindness(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'r.db';store=Store(Path(d)/'prod.db')
            with n.connect(path) as db:
                n.seed(db,KEY,NOW);n.set_state(db,KEY,'ai_enabled',True)
                r=dict(db.execute("SELECT * FROM rules WHERE feature='h1_bp' AND side='BUY'").fetchone())
            r.update(train={'n':35,'stress':2},holdout={'secret':100},forward={'secret':200})
            class Client:
                responses=None
                def __init__(self):self.responses=self;self.count=0
                def create(self,**kw):
                    self.count+=1
                    assert kw['model']=='gpt-6-luna'
                    assert 'secret' not in kw['input'] and 'holdout' not in kw['input']
                    return NS(status='completed',output_text=json.dumps(dict(verdict='retain',reason='test',risk='cost',counterexample='regime')),usage=NS(input_tokens=10,output_tokens=10))
            c=Client()
            settings=NS(ai_quality_review_model='gpt-5.4-mini',max_input_chars=12000,fx_conversion_floor_usd_jpy=150,api_cost_safety_factor=1.5,monthly_api_budget_jpy=3000)
            with patch('fxii.config.load_settings',return_value=settings):
                self.assertTrue(validate_candidate(path,store,{'bid':150},KEY,[r],c,NOW))
                self.assertFalse(validate_candidate(path,store,{'bid':150},KEY,[r],c,NOW+30))
            self.assertEqual(c.count,1)
            with n.connect(path) as db:
                self.assertEqual(l.report(db,KEY)['reviews'][0]['status'],'retain')
    def test_promotion_and_demotion_research_only(self):
        with tempfile.TemporaryDirectory() as d:
            with n.connect(Path(d)/'r.db') as db:
                old=dict(id='base',strategy='A_TREND',side='BUY',horizon=4,feature='baseline',created=NOW)
                new=dict(id='child',strategy='A_TREND',side='BUY',horizon=4,feature='adx',created=NOW)
                def rows(offset):
                    return [dict(at=NOW+i*l.DAY,exit_at=NOW+i*l.DAY+14400,status='closed',net_bp=offset+math.sin(i)*(1+offset/10),stress_bp=offset+math.sin(i)*(1+offset/10)) for i in range(29,110)]
                base=dict(old,status='collecting',attempts=2);chall=dict(new,status='qualified',attempts=2)
                records={'base':rows(0),'child':rows(10)}
                l.register(db,KEY,[old,new],[base,chall],records,NOW+113*l.DAY)
                self.assertEqual(l.report(db,KEY)['registry'][0]['champion'],'child')
                l.register(db,KEY,[old,new],[base,dict(chall,status='failed')],records,NOW+114*l.DAY)
                self.assertEqual(l.report(db,KEY)['registry'][0]['champion'],'base')
                l.register(db,KEY,[old,new],[base,chall],records,NOW+115*l.DAY)
                self.assertEqual(l.report(db,KEY)['registry'][0]['champion'],'base')
    def test_ui_contract(self):
        root=Path(__file__).resolve().parents[1]/'fxii'/'static'
        html=(root/'index.html').read_text(encoding='utf-8')
        js=(root/'nextgen.js').read_text(encoding='utf-8')
        for ident in ('Status','Registry','Gates','Legacy','Replay','Walk','Reviews','Quality','Audit'):
            self.assertIn('id="ngLab'+ident+'"',html)
            self.assertIn("'ngLab"+ident+"'",js)
    def test_swap_proxy_missing_and_zero(self):
        import sqlite3
        from datetime import datetime,timezone
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE manual_swap_history(account,server,at,data)')
        t=datetime(2026,12,9,21,tzinfo=timezone.utc).timestamp()
        a=dict(at=t,bid=150,ask=150);b=dict(at=t+7200,bid=150,ask=150)
        self.assertIsNone(l.swap_proxy(db,KEY,'USDJPY','BUY',a,b))
        self.assertEqual(l.swap_proxy(db,KEY,'USDJPY','BUY',a,dict(b,at=t+10)),0)
        db.execute('INSERT INTO manual_swap_history VALUES(?,?,?,?)',(*KEY,t,json.dumps(dict(basis='assume_daily',pairs={'USDJPY':{'buy':'150'}}))))
        self.assertEqual(l.swap_proxy(db,KEY,'USDJPY','BUY',a,b),3)
if __name__=='__main__':unittest.main()

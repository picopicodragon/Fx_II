from fxii.day13_extended import return_series,forecast_comparison,risk_comparison,clock_evidence
def test_returns():
    assert abs(return_series([{'c':100},{'c':101}])[0]-100)<1e-8
def test_forecast():
    r=dict(symbol='USDJPY',origin=0,target=3600,model='x',status='closed',actual=101,base=100,predicted=101,lo=99,hi=102,momentum=0)
    result=forecast_comparison([r])[0]
    assert result['model_mae']==0 and result['coverage']==1 and not result['adoption_enabled']
def test_risk():
    row=dict(symbol='USDJPY',at=1,features=dict(technical=1,fundamental=-1,trend=1),buy=4,sell=-5)
    result={r['policy']:r for r in risk_comparison([row])}
    assert result['agreement']['holdout']['mean_bp']==0
    assert result['majority']['holdout']['mean_bp']==4
def test_unverified_clock():
    assert clock_evidence(0,0,None)=='unverified'

def test_candidate_replay():
    import sqlite3,json
    from fxii.day13_extended import candidate_replay
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE strategy_evaluations(account,server,at,data)')
    db.execute('CREATE TABLE ai_quality_quotes(account,server,symbol,at,bid,ask)')
    c=dict(strategy='A_TREND',symbol='USDJPY',side='BUY',eligible=False,reason='Participation filter',participation={'base_eligible':True})
    db.execute('INSERT INTO strategy_evaluations VALUES(1,"demo",1000,?)',(json.dumps({'candidates':[c]}),))
    db.executemany('INSERT INTO ai_quality_quotes VALUES(1,"demo","USDJPY",?,?,?)',[(1001,100,100.01),(4600,100.1,100.11)])
    r=candidate_replay(db,(1,'demo'),5000)[0]
    assert r['eligible']['mean_bp']==0 and r['before_participation']['mean_bp']>0
    assert r['blocked_reasons']=={'Participation filter':1}

def test_matched_price_return():
    r=dict(symbol='USDJPY',origin=0,target=3600,status='closed',actual=101,base=100,predicted=100,lo=99,hi=102,momentum=0)
    rows=forecast_comparison([dict(r,model='TimesFM'),dict(r,model='TimesFM / return',predicted=101)])
    p=next(x for x in rows if x.get('comparison'))
    assert p['price_mae']==100 and p['return_mae']==0

def test_h4_return():
    assert return_series([{'c':100},{'c':101},{'c':102},{'c':103},{'c':104}],4)==[400.00000000000034]
def test_weights_purge():
    from fxii.day13_extended import optimize_weights
    rows=[dict(symbol='USDJPY',at=i*3600,features=dict(technical=1,fundamental=-1,trend=0),buy=4,sell=-5) for i in range(90)]
    r=optimize_weights(rows)[0]
    assert r['grid_size']==15 and r['folds'][0]['train_n']==59 and not r['adoption_enabled']
def test_portfolio_replay():
    import sqlite3,json
    from fxii.day13_extended import portfolio_replay
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE strategy_evaluations(account,server,at,data)')
    db.execute('CREATE TABLE ai_quality_quotes(account,server,symbol,at,bid,ask)')
    c=dict(strategy='A_TREND',symbol='USDJPY',side='BUY',eligible=True,score_jpy=1,bar=1,hours=1,plan={'sl':99,'tp':101})
    db.executemany('INSERT INTO strategy_evaluations VALUES(1,"demo",?,?)',[(1000,json.dumps({'candidates':[c]})),(1100,json.dumps({'candidates':[c]}))])
    db.executemany('INSERT INTO ai_quality_quotes VALUES(1,"demo","USDJPY",?,?,?)',[(1001,100,100.01),(1150,101,101.01)])
    r=portfolio_replay(db,(1,'demo'),5000)[0]
    assert r['entries']==1 and r['price_only']['n']==1 and r['missing']==0

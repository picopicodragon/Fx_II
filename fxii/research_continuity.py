"""Account-independent read-only research archive. Never remap broker evidence."""
import time
from .strategy_history import STRATEGIES, curve

SERVER = 'RakutenSecurities-Demo'

def archive(db, now=None):
    now = time.time() if now is None else now
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='strategy_books'").fetchone():return []
    books = db.execute("SELECT * FROM strategy_books WHERE server=? AND started<=? ORDER BY account,strategy",(SERVER,now)).fetchall()
    result=[]
    for b in books:
        b=dict(b)
        trades=[dict(r) for r in db.execute("SELECT * FROM strategy_trades WHERE account=? AND server=? AND strategy=? AND opened<=? ORDER BY opened,id",(b['account'],SERVER,b['strategy'],now))]
        try:
            s=curve(b,trades,b['started'],now)['summary']
        except (ValueError,TypeError,ArithmeticError):
            continue
        result.append(dict(account=b['account'],strategy=b['strategy'],**s))
    return result

def research_archive(db, path, active):
    from .nextgen_models import summary
    keys=[tuple(r) for r in db.execute("SELECT DISTINCT account,server FROM rules WHERE server=? ORDER BY account",(SERVER,))]
    return [dict(account=k[0],active=k==active,
                 samples=db.execute("SELECT COUNT(*) FROM samples WHERE account=? AND server=?",k).fetchone()[0],
                 rules=db.execute("SELECT COUNT(*) FROM rules WHERE account=? AND server=?",k).fetchone()[0], models=summary(db,k,path)['metrics'],
                 proposals=db.execute("SELECT COUNT(*) FROM proposals WHERE account=? AND server=?",k).fetchone()[0]) for k in keys]

def inherit_hypotheses(db,key,now):
    """Copy only immutable AI hypotheses, freshly dated; never copy results or permission."""
    from .nextgen_research import add_rule
    if key[1]!=SERVER:return 0
    rows=db.execute("SELECT * FROM rules WHERE server=? AND account<>? AND source='ai' ORDER BY created,id",(SERVER,key[0])).fetchall()
    count=0
    for r in rows:
        if r['feature'].startswith('pm_'):continue
        if db.execute("SELECT 1 FROM rules WHERE account=? AND server=? AND id=?",(*key,r['id'])).fetchone():continue
        try:
            count+=add_rule(db,key,now,'ai',r['strategy'],r['feature'],r['op'],r['threshold'],r['side'],r['horizon'],note=r['note'])
        except (ValueError,TypeError):continue
    return count

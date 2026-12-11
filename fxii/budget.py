"""Purpose-specific JST quotas; all reservations share one hard monthly ceiling."""
from datetime import datetime, timedelta, timezone
import math
JST=timezone(timedelta(hours=9))
WEIGHTS={'technical':.50,'fundamental':.25,'nextgen_proposal':.10,'nextgen_review':.10,'quality_review':.05}
LIMITS={'technical':(160,3500),'fundamental':(32,700),'nextgen_proposal':(12,300),'nextgen_review':(10,250),'quality_review':(4,60)}

def allocation(budget,spent):
    caps={k:budget*v for k,v in WEIGHTS.items()}
    total=sum(spent.values())
    return {'total':budget,'used':total,'remaining':max(0,budget-total),'caps':caps,'spent':spent,
            'shared':0,'shared_used':0,'shared_remaining':0,
            'legacy_used':sum(v for k,v in spent.items() if k not in caps)}

def permitted(kind,amount,budget,spent):
    return (kind in WEIGHTS and math.isfinite(amount) and amount>0
            and sum(spent.values())+amount<=budget+1e-8
            and spent.get(kind,0)+amount<=budget*WEIGHTS[kind]+1e-8)

def counts(db,kind,now):
    day=datetime.fromtimestamp(now,JST).date().isoformat()
    return tuple(db.execute("""SELECT COALESCE(SUM(CASE WHEN strftime('%Y-%m-%d',at,'unixepoch','+9 hours')=? THEN 1 ELSE 0 END),0),COUNT(*) FROM ledger WHERE kind=? AND strftime('%Y-%m',at,'unixepoch','+9 hours')=?""",(day,kind,day[:7])).fetchone())

def available(db,kind,now):
    daily,monthly=counts(db,kind,now)
    d,m=LIMITS[kind]
    return daily<d and monthly<m

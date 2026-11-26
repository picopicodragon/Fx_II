"""Shared monthly budget: 60% technical, 30% fundamental, 10% common."""
def allocation(budget,spent):
    caps={'technical':budget*.6,'fundamental':budget*.3}
    shared=budget-sum(caps.values())
    overflow=sum(max(0,spent.get(k,0)-v) for k,v in caps.items())
    other=sum(v for k,v in spent.items() if k not in caps)
    total=sum(spent.values())
    return {'total':budget,'used':total,'remaining':max(0,budget-total),
            'caps':caps,'spent':spent,'shared':shared,'shared_used':overflow+other,
            'shared_remaining':max(0,shared-overflow-other)}

def permitted(kind,amount,budget,spent):
    if kind not in ('technical','fundamental') or amount<=0:return False
    updated=dict(spent)
    updated[kind]=updated.get(kind,0)+amount
    a=allocation(budget,updated)
    return a['used']<=budget+1e-8 and a['shared_used']<=a['shared']+1e-8

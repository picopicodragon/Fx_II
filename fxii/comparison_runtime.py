"""Local comparison scheduler; reuse existing analysis, no new paid calls."""
import json,time
from .broker_evidence import AUDUSDObserver,MarkQuote,contract_from
from .comparison import cycle,report

def feeds(engine,primary):
    mark={};entry={}
    if not primary or primary.get('demo')!=1:return mark,entry
    bridges=dict(engine.bridges());bridges['AUDUSD']=AUDUSDObserver(engine.bridge.path/'observe'/'AUDUSD')
    for symbol,b in bridges.items():
        try:
            q=b.snapshot()
            if not q or (q['account'],q['server'])!=(primary['account'],primary['server']):continue
            mark[symbol]=MarkQuote(q,primary)
            try:entry[symbol]=contract_from(b,q,primary)
            except (ValueError,OSError,KeyError,TypeError):pass
        except (ValueError,OSError,KeyError,TypeError):continue
    return mark,entry

def tick(engine,primary,pairs,state,settings,mode):
    if not primary or primary.get('demo')!=1:return
    store=engine.store
    enabled=store.get('comparison_enabled_v1')=='true'
    if not enabled:
        with store.connect() as db:
            if not db.execute('SELECT 1 FROM comparison_positions WHERE closed IS NULL LIMIT 1').fetchone():return
    mark,entry=feeds(engine,primary);candidates={}
    if (state.get('account'),state.get('server'))==(primary['account'],primary['server']) and all(not p.get('positions') for p in pairs.values()):
        for sym,p in pairs.items():
            if not p.get('ready') or (p.get('swap_diagnostic',{}).get('zero_unverified') or p.get('swap_diagnostic',{}).get('audit_blocked')):continue
            x=state.get('pairs',{}).get(sym,{})
            t=x.get('technical') or {};f=x.get('fundamental') or {}
            side=t.get('signal')
            if side not in ('BUY','SELL') or side!=f.get('signal') or min(t.get('confidence',0),f.get('confidence',0))<max(.72,settings.min_confidence):continue
            try:
                d=store.latest_decision('technical' if sym=='USDJPY' else 'technical:'+sym)
                if not d or abs(d['at']-t['at'])>30 or d['signal']!=side:continue
                meta=json.loads(d['metadata'])
                if meta.get('account')!=primary['account'] or meta.get('symbol')!=sym or meta.get('suggested_leverage')!=t.get('suggested_leverage'):continue
                # Independent numerical trend check, not semantic verification of prose.
                m=p['frames']['H4'];h=p['frames']['H1']
                consistent=all((v['ema20']>v['ema50'])==(side=='BUY') and v['ema20']!=v['ema50'] for v in (m,h))
                candidates[sym]=dict(id=d['id'],side=side,fund_side=f['signal'],confidence=min(t['confidence'],f['confidence']),atr=h['atr'],advisory=t.get('suggested_leverage'),at=t['at'],fund_at=f['at'],consistent=consistent,dynamic_cap=1 if max(h['atr_ratio'],m['atr_ratio'])>1.5 else 2)
            except (ValueError,KeyError,TypeError):continue
    # B books remain blocked until AUDUSD analysis is available; do not compare incomplete universes.
    now=time.time()
    for sym in tuple(entry):
        x=state.get('pairs',{}).get(sym,{})
        t=x.get('technical') or {};f=x.get('fundamental') or {}
        if not pairs.get(sym,{}).get('ready') or not all(0<=now-d.get('at',0)<=7200 for d in (t,f)):entry.pop(sym,None)
    cycle(engine.store,primary['account'],primary['server'],mark,candidates,settings,mode,enabled=enabled,demo=True,entry_quotes=entry)

def view(engine,primary):
    if not primary:return dict(mode='comparison_paper_only',execution_enabled=False,books=[])
    q,_=feeds(engine,primary)
    return report(engine.store,primary['account'],primary['server'],q)

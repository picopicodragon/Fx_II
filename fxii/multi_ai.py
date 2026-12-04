"""Shared fundamental request; one ledger reservation for three independent decisions."""
import copy,json,math,os
from datetime import datetime
from zoneinfo import ZoneInfo
from .ai import SCHEMA,SYSTEM,BudgetExceeded,CONTEXT_PROMPT,add_market_context,checked_market_context,normalize_market_context
from .units import SYMBOLS

def analyze_fundamentals(store,settings,evidence,usd_bid,client=None):
    schema=copy.deepcopy(SCHEMA)
    schema['properties']['signal']['enum']=['BUY','SELL','HOLD']
    add_market_context(schema)
    from . import quality_phase2 as phase2
    phase=evidence.get('quality_phase')==phase2.POLICY
    if phase:phase2.add_schema(schema)
    symbols=tuple(SYMBOLS)+(('AUDUSD',) if 'AUDUSD' in evidence.get('pairs',{}) else ())
    batch={'type':'object','additionalProperties':False,'required':list(symbols),'properties':{s:schema for s in symbols}}
    payload=dict(evidence)
    # Keep complete JSON; drop lowest-priority headlines before reserving.
    payload['headlines']=list(payload.get('headlines',[]))
    from .ai_quality import coverage
    while True:
        if 'quality_asof' in payload:
            payload['headline_coverage']=coverage(payload['headlines'],payload.get('pairs',{}),payload['quality_asof'])
            if phase:
                from .quality_features import currency_evidence
                payload['currency_evidence']=currency_evidence(payload.get('pairs',{}),payload.get('quality_market_inputs',{}),payload['headline_coverage'])
        data=json.dumps(payload,ensure_ascii=False,default=str)
        if len(data)<=settings.max_input_chars:break
        if len(payload['headlines'])>4 or (payload['headlines'] and 'quality_asof' not in payload):payload['headlines'].pop()
        elif payload.get('quality_market_inputs',{}).get('indices'):payload['quality_market_inputs']=dict(payload['quality_market_inputs'],indices=payload['quality_market_inputs']['indices'][:-1])
        elif payload.get('quality_market_inputs',{}).get('macro'):payload['quality_market_inputs']=dict(payload['quality_market_inputs'],macro=payload['quality_market_inputs']['macro'][:-1])
        elif payload['headlines']:payload['headlines'].pop()
        else:raise ValueError('Fundamental evidence exceeds input limit')
    if not os.environ.get('OPENAI_API_KEY') and client is None:raise RuntimeError('OPENAI_API_KEY not configured')
    reserve=settings.api_request_reservation_jpy
    ident=store.reserve('fundamental',reserve,settings.monthly_api_budget_jpy,datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m'),partitioned=True)
    if ident is None:raise BudgetExceeded('Monthly fundamental budget would be exceeded')
    try:
        if client is None:
            from openai import OpenAI
            client=OpenAI(timeout=25,max_retries=0)
        response=client.responses.create(model=settings.model,instructions=SYSTEM+CONTEXT_PROMPT+(phase2.PROMPT if phase else '')+(' Distinguish currency-specific evidence, explicit coverage gaps and observed releases versus market expectations. Compare USD, JPY, AUD and MXN drivers independently before deriving pair direction; distinguish already priced-in hypotheses from verified facts. Do not infer policy rates or consensus from headlines. Missing inputs are unknown, not neutral. ' if 'quality_asof' in payload else '')+' Produce an independent fundamental decision for every requested symbol. Consider Banxico for MXN, RBA and China for AUD, Fed for USD and BOJ for JPY pairs; AUDUSD is AUD against USD, not JPY. Give positive estimated carry meaningful weight over the supplied swing_days, including the possibility of a small adverse price move, but never choose a direction unsupported by macro evidence. HOLD where symbol-specific evidence is insufficient. Null prices mean unavailable; never invent live quotes. Closed-market decisions are reference only. Return only the requested objects.',input=data,temperature=.1,max_output_tokens=(3600 if len(symbols)==4 else 2700) if phase else 2000 if len(symbols)==4 else 1500,store=False,text={'format':{'type':'json_schema','name':'fxii_three_fundamentals','strict':True,'schema':batch}})
        if response.status!='completed':raise ValueError('Incomplete batch response')
        result=json.loads(response.output_text)
        if set(result)!=set(symbols):raise ValueError('Unexpected batch symbols')
        normalized=[]
        for s,v in result.items():
            if (set(v)-{'horizon_forecasts'} if phase else set(v))!=(set(schema['required'])-{'horizon_forecasts'} if phase else set(schema['required'])) or v['signal'] not in ('BUY','SELL','HOLD') or type(v['confidence']) not in (int,float) or not math.isfinite(v['confidence']) or not 0<=v['confidence']<=1 or not isinstance(v['reason'],str) or not isinstance(v['risk_flags'],list) or not all(isinstance(x,str) for x in v['risk_flags']):raise ValueError('Invalid batch decision '+s)
            if phase:v['risk_flags']=phase2.checked_flags(v['risk_flags'])
            change=normalize_market_context(v)
            checked_market_context(v)
            if change:normalized.append(s+' '+change)
            if phase:v.update(phase2.metadata(v))
        u=response.usage
        ti=int(u.input_tokens) if u else 0;to=int(u.output_tokens) if u else 0
        yen=(ti*settings.api_price_input_usd_per_m+to*settings.api_price_output_usd_per_m)/1e6*max(settings.fx_conversion_floor_usd_jpy,usd_bid)*settings.api_cost_safety_factor if u else reserve
        store.settle(ident,yen,ti,to,'completed')
        if normalized:store.event('WARN','ai_context','Fundamental context normalized: '+' | '.join(normalized))
        return result,dict(estimated_jpy=yen,input_tokens=ti,output_tokens=to,ledger_id=ident,shared=True),payload
    except Exception:
        store.settle(ident,reserve,0,0,'unknown')
        raise

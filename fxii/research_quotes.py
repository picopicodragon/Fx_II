"""Research-only quote contracts, independent of real account margin.
No broker margin probe, order commands or actual free margin in paper sizing.
The fixed 5% notional reserve is a conservative research assumption compared
with the previously observed ~4% broker margin; not verified broker margin.
"""
from .manual_swap import identity
from .broker_evidence import MarkQuote
from .execution_plan import Contract

PAPER_MARGIN_RATE=.05

def feeds(engine,primary):
    marks={};contracts={}
    try:account=identity(primary)
    except (ValueError,KeyError,TypeError):return marks,contracts
    for symbol,bridge in engine.bridges().items():
        try:
            q=bridge.snapshot()
            if identity(q)!=account or q['server']!=primary['server'] or q['symbol']!=symbol:continue
            mark=MarkQuote(q,primary)
            marks[symbol]=mark
            margin=mark.size*mark.ask*mark.quote_to_jpy*PAPER_MARGIN_RATE
            c=Contract(symbol,mark.bid,mark.ask,mark.size,mark.tick,mark.tick_value,q['min_lot'],q['max_lot'],q['lot_step'],
                       mark.quote_to_jpy,mark.quote_age,mark.conversion_age,margin,q['stop_level']*q['point'])
            c.validate()
            contracts[symbol]=c
        except (ValueError,OSError,KeyError,TypeError,ArithmeticError):continue
    return marks,contracts

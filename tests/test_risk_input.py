from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path

from fxii.config import Settings


def test_risk_input_accepts_trial_and_default_values():
    class Inputs(HTMLParser):
        risk = None
        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'input' and attrs.get('id') == 'risk_per_trade_pct':
                self.risk = attrs

    parser = Inputs()
    parser.feed((Path(__file__).resolve().parents[1] / 'fxii/static/index.html').read_text(encoding='utf-8'))
    assert parser.risk is not None
    low, high, step = (Decimal(parser.risk[k]) for k in ('min', 'max', 'step'))
    assert step == Decimal('0.01')
    for value in ('0.01', '0.5', '1.0', '1.5', '1.51', '5.0'):
        n = Decimal(value)
        assert low <= n <= high and (n - low) % step == 0
        assert Settings(risk_per_trade_pct=float(n)).risk_per_trade_pct == float(n)

import unittest
from fxii.day13_research import proposal_due,forecast_gate,compare
from fxii.day13_monitor import traffic
from fxii.budget import LIMITS
class Day13(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(LIMITS['nextgen_proposal'],(12,300))
        self.assertEqual(LIMITS['nextgen_review'],(10,250))
        self.assertEqual(LIMITS['quality_review'],(4,60))
    def test_schedule(self):
        a={'samples':30};b={'samples':50}
        self.assertFalse(proposal_due(1001,1000,a,b)[0])
        self.assertTrue(proposal_due(2800,1000,a,b)[0])
        self.assertFalse(proposal_due(20000,1000,a,a)[0])
        self.assertTrue(proposal_due(20000,1000,a,{'samples':31})[0])
    def test_gate(self):
        self.assertEqual(forecast_gate([(3,1)]*30)['status'],'underperforming')
        self.assertFalse(forecast_gate([(1,1)]*30)['adoption_enabled'])
    def test_matched(self):
        rows=[dict(at=i*86400,symbol='USDJPY',features={'trend':1,'technical':-1},buy=-2,sell=1) for i in range(100)]
        r=compare(rows)[0]
        self.assertEqual(r['delta_bp'],2)
        self.assertFalse(r['execution_enabled'])
    def test_traffic(self):
        r=traffic([dict(at=1800000000,network_interval_seconds=60,network_tx_bps=8,network_rx_bps=16)],1800000000)
        self.assertEqual(r['periods']['day']['tx_bytes'],60)
        self.assertIsNone(r['fxii_bytes'])

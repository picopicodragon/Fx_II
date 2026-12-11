import unittest
from fxii.network_health import sample_network
class NetworkHealth(unittest.TestCase):
    def test_delta(self):
        p,x=sample_network(None,1,100,200)
        self.assertIsNone(x['network_rx_bps'])
        p,x=sample_network(p,61,700,1400)
        self.assertEqual(x['network_tx_bps'],80)
        self.assertEqual(x['network_rx_bps'],160)
        self.assertIsNone(sample_network(p,121,10,20)[1]['network_rx_bps'])
        self.assertIsNone(sample_network(p,500,1000,2000)[1]['network_rx_bps'])

import unittest
from remgu import Probe


class TestProbe(unittest.TestCase):
    def test_collects_adapter_diagnostics(self):
        from .probe_data_adapter import Adapter
        self.assertEqual(Probe(Adapter()).collect(), {'status': 'available', 'data': {'gradient_norm': 0.5}})

    def test_reports_unavailable_when_contract_missing(self):
        self.assertEqual(Probe(object()).collect()['status'], 'unavailable')

    def test_rejects_invalid_adapter_payload(self):
        from .empty_probe_adapter import Adapter
        with self.assertRaises(TypeError):
            Probe(Adapter()).collect()

import unittest
from unittest.mock import Mock
from remgu import ProviderRetryPolicy


class TestProviderRetryPolicy(unittest.TestCase):
    def test_retry_after_seconds(self):
        self.assertEqual(ProviderRetryPolicy.retry_after('3'), 3.0)

    def test_retries_then_succeeds(self):
        operation = Mock(side_effect=[RuntimeError('temporary'), 'ok'])
        result=ProviderRetryPolicy(sleep=Mock()).run(operation)
        self.assertEqual(result,'ok')
        self.assertEqual(operation.call_count,2)

import unittest
from remgu import ProviderRetryPolicy
class TestProviderRetryPolicy(unittest.TestCase):
    def test_retry_after_seconds(self):
        self.assertEqual(ProviderRetryPolicy.retry_after('3'), 3.0)
    def test_retries_then_succeeds(self):
        calls=[]
        def op():
            calls.append(1)
            if len(calls)<2: raise RuntimeError('temporary')
            return 'ok'
        result=ProviderRetryPolicy(sleep=lambda _:None).run(op)
        self.assertEqual(result,'ok')
        self.assertEqual(len(calls),2)

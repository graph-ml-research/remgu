import unittest
from remgu import FetchResult


class TestFetchResult(unittest.TestCase):
    def test_holds_response_metadata(self):
        result=FetchResult('https://example.org',200,b'ok','text/plain')
        self.assertEqual(result.status,200)
        self.assertEqual(result.content,b'ok')

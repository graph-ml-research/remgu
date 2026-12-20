import unittest
from remgu import SearchCancellationToken, SearchCancelledError


class TestSearchCancellationToken(unittest.TestCase):
    def test_cooperative_cancel(self):
        token=SearchCancellationToken(); token.cancel()
        with self.assertRaises(SearchCancelledError): token.raise_if_cancelled()

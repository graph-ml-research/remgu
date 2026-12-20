import unittest
from remgu import SafeURLFetcher


class TestSafeURLFetcher(unittest.TestCase):
    def test_blocks_loopback_and_private_addresses(self):
        fetcher = SafeURLFetcher(resolver=lambda *a, **k: [(None,None,None,None,('127.0.0.1',0))])
        with self.assertRaises(ValueError): fetcher.fetch('http://example.test')
        with self.assertRaises(ValueError): fetcher.fetch('http://127.0.0.1')

    def test_rejects_non_http_scheme(self):
        with self.assertRaises(ValueError): SafeURLFetcher().fetch('file:///etc/passwd')

    def test_rejects_private_dns_answer(self):
        fetcher=SafeURLFetcher(resolver=lambda *a, **k: [(None,None,None,None,('192.168.1.10',0))])
        with self.assertRaises(ValueError): fetcher.fetch('https://research.example')

    def test_validates_and_returns_pinned_public_ip(self):
        fetcher = SafeURLFetcher(resolver=lambda *a, **k: [
            (None, None, None, None, ('8.8.8.8', 0))])
        self.assertEqual(fetcher._resolve_public('https://research.example'),
                         ('https', 'research.example', 443, '8.8.8.8'))

    def test_rejects_mixed_public_and_private_dns_answers(self):
        fetcher = SafeURLFetcher(resolver=lambda *a, **k: [
            (None, None, None, None, ('8.8.8.8', 0)),
            (None, None, None, None, ('10.0.0.2', 0))])
        with self.assertRaises(ValueError):
            fetcher._resolve_public('https://mixed.example')

"""Tests for the DNS-pinned HTTPS transport connection."""

import unittest

from remgu.knowledge.pinned_https_connection import _PinnedHTTPSConnection


class TestPinnedHTTPSConnection(unittest.TestCase):
    """Verify the transport connects to a validated IP but keeps the TLS hostname."""

    def test_connection_uses_pinned_address_and_original_hostname(self):
        """Keep the address and TLS server name as separate connection fields."""
        connection = _PinnedHTTPSConnection("93.184.216.34", 443, "example.org", 2.0)
        self.assertEqual(connection.host, "93.184.216.34")
        self.assertEqual(connection._server_hostname, "example.org")
        self.assertEqual(connection.timeout, 2.0)
        connection.close()

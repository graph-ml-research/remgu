"""Tests for the local dashboard HTTP request handler."""

import http.client
import json
import unittest

from remgu import DashboardServer


class TestRequestHandler(unittest.TestCase):
    """Verify the handler exposes safe state and rejects unknown endpoints."""

    def test_state_endpoint_returns_dashboard_snapshot(self):
        """Serve a JSON snapshot through the standard-library HTTP server."""
        server = DashboardServer({"status": "ready"})
        url = server.start()
        try:
            port = int(url.rsplit(":", 1)[1].rstrip("/"))
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            connection.request("GET", "/api/state")
            response = connection.getresponse()
            payload = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 200)
            self.assertEqual(payload["state"]["status"], "ready")
            connection.close()
        finally:
            server.stop()

    def test_unknown_endpoint_returns_not_found(self):
        """Return a bounded 404 response for paths outside the dashboard API."""
        server = DashboardServer()
        url = server.start()
        try:
            port = int(url.rsplit(":", 1)[1].rstrip("/"))
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            connection.request("GET", "/unknown")
            response = connection.getresponse()
            self.assertEqual(response.status, 404)
            self.assertEqual(response.read(), b"Not found")
            connection.close()
        finally:
            server.stop()

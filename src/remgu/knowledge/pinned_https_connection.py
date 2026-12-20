"""Bounded HTTP retrieval with DNS validation and transport-level IP pinning."""

from __future__ import annotations

from ipaddress import ip_address

from urllib.parse import urlparse, urljoin

from urllib.request import Request

from urllib.error import HTTPError

import http.client

import socket

import ssl

from remgu.knowledge.fetch_result import FetchResult


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to a validated IP while retaining the original TLS SNI hostname."""

    def __init__(self, address: str, port: int, hostname: str, timeout: float) -> None:
        """Init.
        
        Args:
            address: address value used by this operation.
            port: port value used by this operation.
            hostname: hostname value used by this operation.
            timeout: Maximum time allowed for the operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        super().__init__(address, port=port, timeout=timeout, context=ssl.create_default_context())
        self._server_hostname = hostname

    def connect(self) -> None:
        """Connect.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        sock = socket.create_connection((self.host, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self._server_hostname)

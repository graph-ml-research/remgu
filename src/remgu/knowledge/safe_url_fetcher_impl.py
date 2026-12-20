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

from .pinned_https_connection import _PinnedHTTPSConnection


class SafeURLFetcher:
    """Fetch public HTTP(S) resources; default transport pins DNS resolution to the socket."""

    def __init__(self, timeout: float = 10.0, max_bytes: int = 5_000_000, max_redirects: int = 3,
                 resolver=None, opener_factory=None) -> None:
        """Init.
        
        Args:
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
            max_bytes: max bytes value used by this operation. Optional; defaults to the configured value.
            max_redirects: max redirects value used by this operation. Optional; defaults to the configured value.
            resolver: resolver value used by this operation. Optional; defaults to the configured value.
            opener_factory: opener factory value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if timeout <= 0 or max_bytes < 1 or max_redirects < 0:
            raise ValueError("timeout, max_bytes and max_redirects must be positive bounds")
        self.timeout, self.max_bytes, self.max_redirects = timeout, max_bytes, max_redirects
        self.resolver = resolver or socket.getaddrinfo
        self.opener_factory = opener_factory

    def _resolve_public(self, url: str) -> tuple[str, str, int, str]:
        """Resolve public.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            tuple[str, str, int, str]: The tuple[str, str, int, str] produced by this operation: resolve public.
        """
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Only credential-free HTTP(S) URLs are allowed")
        host = parsed.hostname.rstrip(".").lower()
        if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local")):
            raise ValueError("Local hostnames are not allowed")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            literal = ip_address(host)
            addresses = [literal]
        except ValueError:
            try:
                records = self.resolver(host, port, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError(f"Unable to resolve host: {host}") from exc
            addresses = [ip_address(record[4][0]) for record in records]
        if not addresses or any(not address.is_global for address in addresses):
            raise ValueError("Private, loopback, link-local and reserved addresses are not allowed")
        # One validated address is used for both TCP connect and TLS SNI/certificate verification.
        return parsed.scheme, host, port, str(addresses[0])

    def _fetch_pinned(self, url: str) -> tuple[int, bytes, str, str | None]:
        """Fetch pinned.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            tuple[int, bytes, str, str | None]: The tuple[int, bytes, str, str | None] produced by this operation: fetch pinned.
        """
        scheme, host, port, address = self._resolve_public(url)
        parsed = urlparse(url)
        target = parsed.path or "/"
        if parsed.query:
            target += "?" + parsed.query
        header_host = f"[{host}]" if ":" in host else host
        host_header = header_host if port in ({80} if scheme == "http" else {443}) else f"{header_host}:{port}"
        if scheme == "https":
            connection = _PinnedHTTPSConnection(address, port, host, self.timeout)
        else:
            connection = http.client.HTTPConnection(address, port=port, timeout=self.timeout)
        try:
            connection.request("GET", target, headers={"Host": host_header,
                "User-Agent": "ReMgu/0.8.4", "Accept": "*/*", "Connection": "close"})
            response = connection.getresponse()
            location = response.getheader("Location")
            content_type = response.getheader("Content-Type", "")
            body = response.read(self.max_bytes + 1)
            if len(body) > self.max_bytes:
                raise ValueError("Response exceeds configured size limit")
            return response.status, body, content_type, location
        finally:
            connection.close()

    def fetch(self, url: str) -> FetchResult:
        """Fetch.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            FetchResult: The FetchResult produced by this operation: fetch.
        """
        current = url
        if self.opener_factory:
            return self._fetch_with_injected_opener(current)
        for redirect_count in range(self.max_redirects + 1):
            status, body, content_type, location = self._fetch_pinned(current)
            if status in {301, 302, 303, 307, 308} and location:
                if redirect_count >= self.max_redirects:
                    raise ValueError("Too many redirects")
                current = urljoin(current, location)
                continue
            if status >= 400:
                raise RuntimeError(f"HTTP {status}")
            return FetchResult(current, status, body, content_type)
        raise ValueError("Too many redirects")

    def _fetch_with_injected_opener(self, url: str) -> FetchResult:
        """Test seam for deterministic response fixtures; production uses the pinned transport.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            FetchResult: The FetchResult produced by this operation: test seam for deterministic response fixtures; production uses the pinned transport.
        """
        current = url
        opener = self.opener_factory()
        for redirect_count in range(self.max_redirects + 1):
            self._resolve_public(current)
            request = Request(current, headers={"User-Agent": "ReMgu/0.8.4", "Accept": "*/*"})
            try:
                response = opener.open(request, timeout=self.timeout)
            except HTTPError as exc:
                if exc.code in {301, 302, 303, 307, 308} and exc.headers.get("Location"):
                    if redirect_count >= self.max_redirects:
                        raise ValueError("Too many redirects")
                    current = urljoin(current, exc.headers["Location"])
                    continue
                raise
            with response:
                body = response.read(self.max_bytes + 1)
                if len(body) > self.max_bytes:
                    raise ValueError("Response exceeds configured size limit")
                return FetchResult(current, response.status, body, response.headers.get("Content-Type", ""))
        raise ValueError("Too many redirects")

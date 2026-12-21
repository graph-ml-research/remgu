# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""OpenReview venue and submission search adapter."""
from __future__ import annotations
from typing import Any, Callable
from urllib.parse import quote
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class OpenReviewAdapter:
    """Search OpenReview submissions, optionally filtering venue, year and status."""

    def __init__(self, timeout: float = 12.0, transport: Callable[[str, float], Any] | None = None, retry_policy=None) -> None:
        """Init.
        
        Args:
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
            transport: transport value used by this operation. Optional; defaults to the configured value.
            retry_policy: retry policy value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.timeout, self.transport = timeout, transport or self._http_json
        from remgu.knowledge.provider_retry_policy import ProviderRetryPolicy
        self.retry_policy = retry_policy or ProviderRetryPolicy()

    @staticmethod
    def _http_json(url: str, timeout: float) -> Any:
        """Http json.
        
        Args:
            url: URL of the remote resource.
            timeout: Maximum time allowed for the operation.
        
        Returns:
            Any: The Any produced by this operation: http json.
        """
        with urlopen(Request(url, headers={"User-Agent": "ReMgu/0.8.3"}), timeout=timeout) as response:
            return json.loads(response.read(5_000_001).decode("utf-8"))

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        """Return whether an OpenReview transport error can be retried.

        Args:
            exc: Exception raised by the provider transport.

        Returns:
            bool: Whether the exception is a retryable HTTP or URL error.
        """
        return (isinstance(exc, HTTPError) and (exc.code == 429 or 500 <= exc.code < 600)) or isinstance(exc, URLError)

    @staticmethod
    def _retry_after(exc: Exception) -> str | None:
        """Return the retry delay requested by OpenReview, if supplied.

        Args:
            exc: Exception raised by the provider transport.

        Returns:
            str | None: Retry-After header value, or None when unavailable.
        """
        return exc.headers.get("Retry-After") if isinstance(exc, HTTPError) else None

    @staticmethod
    def _content_value(content: dict[str, Any], key: str) -> Any:
        """Read a scalar or value-wrapped OpenReview content field.

        Args:
            content: OpenReview note content mapping.
            key: Name of the content field to read.

        Returns:
            Any: The unwrapped field value, or None when the field is absent.
        """
        raw = content.get(key)
        return raw.get("value") if isinstance(raw, dict) else raw

    def search(self, query: str, *, venue: str | None = None, year: int | None = None,
               status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Search.
        
        Args:
            query: Search query to execute.
            venue: venue value used by this operation.
            year: year value used by this operation.
            status: status value used by this operation.
            limit: Maximum number of items or characters to process.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: search.
        """
        if not query.strip(): raise ValueError("query must not be empty")
        url = f"https://api2.openreview.net/notes?content.title={quote(query)}&limit={max(1, min(limit, 100))}"
        data = self.retry_policy.run(lambda: self.transport(url, self.timeout), retryable=self._is_retryable, retry_after=self._retry_after)
        results = []
        for note in data.get("notes", []):
            content = note.get("content", {})
            item = {"id": note.get("id"), "title": self._content_value(content, "title") or "", "abstract": self._content_value(content, "abstract"),
                    "authors": self._content_value(content, "authors") or [], "venue": self._content_value(content, "venue") or self._content_value(content, "venueid"),
                    "year": self._content_value(content, "year"), "status": self._content_value(content, "decision") or self._content_value(content, "venue"),
                    "url": "https://openreview.net/forum?id=" + str(note.get("id")), "source": "openreview"}
            if venue and venue.casefold() not in str(item["venue"] or "").casefold(): continue
            if year and str(item["year"]) != str(year): continue
            if status and status.casefold() not in str(item["status"] or "").casefold(): continue
            results.append(item)
        return results

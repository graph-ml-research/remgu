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
        self.timeout, self.transport = timeout, transport or self._http_json
        from remgu.knowledge.provider_retry_policy import ProviderRetryPolicy
        self.retry_policy = retry_policy or ProviderRetryPolicy()
    @staticmethod
    def _http_json(url: str, timeout: float) -> Any:
        with urlopen(Request(url, headers={"User-Agent": "ReMgu/0.8.3"}), timeout=timeout) as response:
            return json.loads(response.read(5_000_001).decode("utf-8"))
    def search(self, query: str, *, venue: str | None = None, year: int | None = None,
               status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if not query.strip(): raise ValueError("query must not be empty")
        url = f"https://api2.openreview.net/notes?content.title={quote(query)}&limit={max(1, min(limit, 100))}"
        def retryable(exc): return (isinstance(exc, HTTPError) and (exc.code == 429 or 500 <= exc.code < 600)) or isinstance(exc, URLError)
        def retry_after(exc): return exc.headers.get("Retry-After") if isinstance(exc, HTTPError) else None
        data = self.retry_policy.run(lambda: self.transport(url, self.timeout), retryable=retryable, retry_after=retry_after)
        results = []
        for note in data.get("notes", []):
            content = note.get("content", {})
            def value(key):
                raw = content.get(key)
                return raw.get("value") if isinstance(raw, dict) else raw
            item = {"id": note.get("id"), "title": value("title") or "", "abstract": value("abstract"),
                    "authors": value("authors") or [], "venue": value("venue") or value("venueid"),
                    "year": value("year"), "status": value("decision") or value("venue"),
                    "url": "https://openreview.net/forum?id=" + str(note.get("id")), "source": "openreview"}
            if venue and venue.casefold() not in str(item["venue"] or "").casefold(): continue
            if year and str(item["year"]) != str(year): continue
            if status and status.casefold() not in str(item["status"] or "").casefold(): continue
            results.append(item)
        return results

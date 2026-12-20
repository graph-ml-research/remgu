# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Citation graph retrieval through Semantic Scholar's public API."""
from __future__ import annotations
from typing import Any, Callable
from urllib.parse import quote
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class CitationSearch:
    """Retrieve references and citing papers; API availability depends on provider limits."""

    def __init__(self, timeout: float = 12.0, transport: Callable[[str, float], Any] | None = None,
                 api_key: str | None = None, retry_policy=None,
                 fallback_providers: dict[str, Callable[[str, str, int], list[dict[str, Any]]]] | None = None) -> None:
        """Init.
        
        Args:
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
            transport: transport value used by this operation. Optional; defaults to the configured value.
            api_key: api key value used by this operation. Optional; defaults to the configured value.
            retry_policy: retry policy value used by this operation. Optional; defaults to the configured value.
            fallback_providers: fallback providers value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.timeout, self.transport, self.api_key = timeout, transport or self._http_json, api_key
        self.fallback_providers = dict(fallback_providers or {})
        self.last_provider = "semantic_scholar"
        from remgu.knowledge.provider_retry_policy import ProviderRetryPolicy
        self.retry_policy = retry_policy or ProviderRetryPolicy()

    def _http_json(self, url: str, timeout: float) -> Any:
        """Http json.
        
        Args:
            url: URL of the remote resource.
            timeout: Maximum time allowed for the operation.
        
        Returns:
            Any: The Any produced by this operation: http json.
        """
        headers = {"User-Agent": "ReMgu/0.8.3"}
        if self.api_key: headers["x-api-key"] = self.api_key
        with urlopen(Request(url, headers=headers), timeout=timeout) as response:
            if response.status != 200: raise RuntimeError(f"HTTP {response.status}")
            return json.loads(response.read(5_000_001).decode("utf-8"))

    @staticmethod
    def _is_retryable(exc: Exception) -> bool:
        """Return whether a citation-provider error can be retried.

        Args:
            exc: Exception raised by the provider transport.

        Returns:
            bool: Whether the exception represents a retryable HTTP or URL error.
        """
        return (isinstance(exc, HTTPError) and (exc.code == 429 or 500 <= exc.code < 600)) or isinstance(exc, URLError)

    @staticmethod
    def _retry_after(exc: Exception) -> str | None:
        """Return a provider-requested retry delay when available.

        Args:
            exc: Exception raised by the provider transport.

        Returns:
            str | None: Retry-After header value, or None when unavailable.
        """
        return exc.headers.get("Retry-After") if isinstance(exc, HTTPError) else None

    def _records(self, paper_id: str, relation: str, limit: int) -> list[dict[str, Any]]:
        """Records.
        
        Args:
            paper_id: Identifier of the publication.
            relation: relation value used by this operation.
            limit: Maximum number of items or characters to process.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: records.
        """
        if relation not in {"references", "citations"}: raise ValueError("Unsupported citation relation")
        url=f"https://api.semanticscholar.org/graph/v1/paper/{quote(paper_id, safe='')}/{relation}?limit={max(1,min(limit,1000))}&fields=title,authors,year,externalIds,url"
        try:
            data=self.retry_policy.run(lambda: self.transport(url,self.timeout),retryable=self._is_retryable,retry_after=self._retry_after)
            key="citedPaper" if relation == "references" else "citingPaper"
            output=[]
            for entry in data.get("data",[]):
                item=entry.get(key, entry)
                ids=item.get("externalIds") or {}
                output.append({"id":item.get("paperId") or ids.get("DOI"),"title":item.get("title"),
                               "authors":[a.get("name","") for a in item.get("authors",[])],
                               "year":item.get("year"),"doi":ids.get("DOI"),"url":item.get("url"),
                               "relation":relation,"source":"semantic_scholar"})
            self.last_provider = "semantic_scholar"
            return output
        except Exception as primary_error:
            failures = [primary_error]
            for provider, fallback in self.fallback_providers.items():
                try:
                    records = fallback(paper_id, relation, limit)
                    normalized = []
                    for record in records:
                        item = dict(record)
                        item.setdefault("relation", relation)
                        item.setdefault("source", provider)
                        normalized.append(item)
                    self.last_provider = provider
                    return normalized[:max(1, min(limit, 1000))]
                except Exception as fallback_error:
                    failures.append(fallback_error)
            if len(failures) > 1:
                raise RuntimeError("All citation providers failed: " + "; ".join(str(error) for error in failures)) from primary_error
            raise

    def references(self, paper_id: str, limit: int = 100) -> list[dict[str, Any]]:
        """References.
        
        Args:
            paper_id: Identifier of the publication.
            limit: Maximum number of items or characters to process. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: references.
        """
        return self._records(paper_id,"references",limit)

    def citations(self, paper_id: str, limit: int = 100) -> list[dict[str, Any]]:
        """Citations.
        
        Args:
            paper_id: Identifier of the publication.
            limit: Maximum number of items or characters to process. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: citations.
        """
        return self._records(paper_id,"citations",limit)

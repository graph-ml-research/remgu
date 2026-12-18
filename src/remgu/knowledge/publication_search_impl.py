"""Additive Research Discovery services: materials, representations and external search.

The module is deliberately file-backed and uses only the Python standard library
plus the project's existing PyYAML dependency.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from datetime import datetime, timezone, timedelta

from hashlib import sha256

from pathlib import Path

from typing import Any, Callable

from urllib.parse import quote, urlparse

from urllib.request import Request, urlopen

from urllib.error import URLError, HTTPError

import json

import re

import time

import yaml

MATERIAL_TYPES = {"paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"}

PROVIDERS = ("openalex", "crossref", "semantic_scholar")

def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def _slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-.")
    if not value:
        raise ValueError("ID must contain letters or digits")
    return value

from .research_material_manager import ResearchMaterialManager

class PublicationSearch:
    """Independent, concurrent OpenAlex/Crossref/Semantic Scholar adapters."""

    def __init__(self, base_path: str | Path = ".research", timeout: float = 12.0,
                 cache_ttl: int = 86400, max_workers: int = 3,
                 transport: Callable[[str, float], Any] | None = None, retry_policy=None, retry_policies=None) -> None:
        self.base_path = Path(base_path)
        self.cache_dir = self.base_path / "discovery" / "cache"
        self.timeout, self.cache_ttl = timeout, cache_ttl
        self.max_workers = max(1, min(max_workers, 3))
        self.transport = transport or self._http_json
        from remgu.knowledge.provider_retry_policy import ProviderRetryPolicy
        self.retry_policy = retry_policy or ProviderRetryPolicy()
        self.retry_policies = retry_policies or {name: ProviderRetryPolicy() for name in PROVIDERS}

    @staticmethod
    def _http_json(url: str, timeout: float) -> Any:
        request = Request(url, headers={"User-Agent": "ReMgu-ResearchDiscovery/0.6 (mailto:research@example.org)",
                                       "Accept": "application/json"})
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
            return json.loads(response.read(8 * 1024 * 1024).decode("utf-8"))

    def _cached(self, provider: str, query: str, fetch: Callable[[], Any]) -> Any:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        key = sha256(f"{provider}:{query}".encode()).hexdigest()
        path = self.cache_dir / f"{provider}-{key}.json"
        if path.exists():
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(entry["cached_at"].replace("Z", "+00:00"))).total_seconds()
                if age < self.cache_ttl:
                    return entry["data"]
            except (ValueError, KeyError, json.JSONDecodeError):
                pass
        def retryable(exc: Exception) -> bool:
            if isinstance(exc, HTTPError):
                return exc.code == 429 or 500 <= exc.code < 600
            return isinstance(exc, URLError)
        def retry_after(exc: Exception) -> str | None:
            return exc.headers.get("Retry-After") if isinstance(exc, HTTPError) else None
        policy = self.retry_policies.get(provider, self.retry_policy)
        data = policy.run(fetch, retryable=retryable, retry_after=retry_after)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"cached_at": _now(), "data": data}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return data

    def _openalex(self, query: str) -> list[dict[str, Any]]:
        url = "https://api.openalex.org/works?search=" + quote(query) + "&per-page=25"
        data = self._cached("openalex", query, lambda: self.transport(url, self.timeout))
        out = []
        for w in data.get("results", []):
            out.append({"title": w.get("title") or "", "authors": [a.get("author", {}).get("display_name", "") for a in w.get("authorships", [])],
                        "year": w.get("publication_year"), "doi": w.get("doi"), "url": w.get("doi") or w.get("id"),
                        "abstract": self._abstract(w.get("abstract_inverted_index")), "source": "openalex",
                        "cited_by_count": w.get("cited_by_count", 0), "openalex_id": w.get("id")})
        return out

    @staticmethod
    def _abstract(index: Any) -> str | None:
        if not isinstance(index, dict):
            return None
        words = {}
        for word, positions in index.items():
            for position in positions:
                words[int(position)] = word
        return " ".join(words[k] for k in sorted(words))

    def _crossref(self, query: str) -> list[dict[str, Any]]:
        url = "https://api.crossref.org/works?query=" + quote(query) + "&rows=25"
        data = self._cached("crossref", query, lambda: self.transport(url, self.timeout))
        out = []
        for w in data.get("message", {}).get("items", []):
            date = w.get("published-print") or w.get("published-online") or {}
            parts = date.get("date-parts", [[None]])[0]
            out.append({"title": (w.get("title") or [""])[0], "authors": [f"{a.get('given','')} {a.get('family','')}".strip() for a in w.get("author", [])],
                        "year": parts[0] if parts else None, "doi": w.get("DOI"), "url": w.get("URL"),
                        "abstract": w.get("abstract"), "source": "crossref", "cited_by_count": w.get("is-referenced-by-count", 0)})
        return out

    def _semantic_scholar(self, query: str) -> list[dict[str, Any]]:
        url = "https://api.semanticscholar.org/graph/v1/paper/search?query=" + quote(query) + "&limit=25&fields=title,authors,year,abstract,externalIds,url,citationCount,paperId"
        data = self._cached("semantic_scholar", query, lambda: self.transport(url, self.timeout))
        out = []
        for w in data.get("data", []):
            ids = w.get("externalIds") or {}
            out.append({"title": w.get("title") or "", "authors": [a.get("name", "") for a in w.get("authors", [])],
                        "year": w.get("year"), "doi": ids.get("DOI"), "url": w.get("url"),
                        "abstract": w.get("abstract"), "source": "semantic_scholar",
                        "cited_by_count": w.get("citationCount", 0), "semantic_scholar_id": w.get("paperId")})
        return out

    def search(self, query: str, *, providers: tuple[str, ...] = PROVIDERS, doi: str | None = None,
               author: str | None = None, year: int | None = None, year_from: int | None = None,
               year_to: int | None = None, concepts: list[str] | None = None, methods: list[str] | None = None,
               query_planner=None, cancellation_token=None) -> dict[str, Any]:
        if not query.strip():
            raise ValueError("Search query must not be empty")
        adapters = {"openalex": self._openalex, "crossref": self._crossref, "semantic_scholar": self._semantic_scholar}
        unknown = set(providers) - set(adapters)
        if unknown:
            raise ValueError(f"Unknown providers: {sorted(unknown)}")
        from remgu.knowledge.search_query_planner import SearchQueryPlanner
        planner = query_planner or SearchQueryPlanner()
        queries = planner.plan(query, concepts=concepts, methods=methods)
        started = time.monotonic()
        statuses: dict[str, Any] = {}
        results: list[dict[str, Any]] = []
        # Provider/query tasks are independent. Pending work is cancelled on timeout or user cancellation.
        pool = ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, len(providers) * len(queries))))
        futures = {pool.submit(adapters[name], planned_query): (name, planned_query)
                   for name in providers for planned_query in queries}
        pending = set(futures)
        deadline = time.monotonic() + self.timeout + 2
        try:
            while pending:
                if cancellation_token is not None and cancellation_token.cancelled:
                    for future in pending:
                        name, _ = futures[future]
                        future.cancel()
                        statuses[name] = {"status": "cancelled", "error": "Cancelled by user"}
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    for future in pending:
                        name, _ = futures[future]
                        future.cancel()
                        statuses[name] = {"status": "timeout", "error": "Provider search exceeded the overall timeout"}
                    break
                completed, pending = wait(pending, timeout=min(0.1, remaining), return_when=FIRST_COMPLETED)
                for future in completed:
                    name, _ = futures[future]
                    try:
                        items = future.result()
                        previous = statuses.get(name, {"status": "success", "count": 0})
                        previous["count"] += len(items)
                        statuses[name] = previous
                        results.extend(items)
                    except Exception as exc:
                        statuses[name] = {"status": "error", "error": str(exc)}
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        merged: dict[str, dict[str, Any]] = {}
        ambiguous = []
        for item in results:
            item_doi = (item.get("doi") or "").lower().replace("https://doi.org/", "")
            key = "doi:" + item_doi if item_doi else "title:" + re.sub(r"\W+", "", item.get("title", "").casefold())
            if key == "title:":
                continue
            if key in merged:
                current = merged[key]
                current.setdefault("sources", [current.get("source")])
                if item.get("source") not in current["sources"]:
                    current["sources"].append(item.get("source"))
                for field in ("abstract", "url", "year", "authors"):
                    if not current.get(field) and item.get(field):
                        current[field] = item[field]
                current["cited_by_count"] = max(current.get("cited_by_count") or 0, item.get("cited_by_count") or 0)
            else:
                item = dict(item)
                item["sources"] = [item.get("source")]
                merged[key] = item
        terms = set(re.findall(r"[\w-]+", query.casefold()))
        ranked = []
        for item in merged.values():
            if doi and (item.get("doi") or "").casefold().removeprefix("https://doi.org/") != doi.casefold().removeprefix("https://doi.org/"):
                continue
            if author and not any(author.casefold() in name.casefold() for name in item.get("authors", [])):
                continue
            if year is not None and item.get("year") != year:
                continue
            if year_from is not None and (item.get("year") is None or item["year"] < year_from):
                continue
            if year_to is not None and (item.get("year") is None or item["year"] > year_to):
                continue
            title_terms = set(re.findall(r"[\w-]+", (item.get("title") or "").casefold()))
            abstract_terms = set(re.findall(r"[\w-]+", (item.get("abstract") or "").casefold()))
            overlap = len(terms & title_terms)
            abstract_overlap = len(terms & abstract_terms)
            item["relevance_score"] = round(overlap * 2 + abstract_overlap / max(1, len(terms)), 3)
            item["relevance_reason"] = f"{overlap} query term(s) in title; {abstract_overlap} in abstract"
            ranked.append(item)
        ranked.sort(key=lambda x: (-x["relevance_score"], -(x.get("cited_by_count") or 0), x.get("title", "").casefold()))
        session = {"id": f"search-{int(time.time())}", "query": query, "planned_queries": queries, "created_at": _now(),
                   "provider_status": statuses, "results": ranked, "registered": [],
                   "elapsed_seconds": round(time.monotonic() - started, 3)}
        ResearchMaterialManager(self.base_path).save_session(session)
        return session

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Independent dataset catalog adapters with normalized metadata."""
from __future__ import annotations
from typing import Any, Callable
from urllib.parse import quote
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class DatasetSearch:
    """Search Hugging Face, Zenodo, OpenML, Kaggle and DataCite independently."""
    PROVIDERS = ("huggingface", "zenodo", "openml", "kaggle", "datacite")
    def __init__(self, timeout: float = 12.0, transport: Callable[[str, float, dict[str, str] | None], Any] | None = None,
                 kaggle_username: str | None = None, kaggle_key: str | None = None, retry_policies=None) -> None:
        self.timeout, self.transport = timeout, transport or self._http_json
        self.kaggle_username, self.kaggle_key = kaggle_username, kaggle_key
        from remgu.knowledge.provider_retry_policy import ProviderRetryPolicy
        self.retry_policies = retry_policies or {name: ProviderRetryPolicy() for name in self.PROVIDERS}

    @staticmethod
    def _http_json(url: str, timeout: float, headers: dict[str, str] | None = None) -> Any:
        request = Request(url, headers={"User-Agent": "ReMgu/0.8.3", **(headers or {})})
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(f"HTTP {response.status}")
            return json.loads(response.read(5_000_001).decode("utf-8"))

    @staticmethod
    def _normalize(provider: str, title: str, url: str | None, *, identifier: str | None = None,
                   description: str | None = None, license_name: str | None = None,
                   size_bytes: int | None = None, version: str | None = None,
                   created: str | None = None, updated: str | None = None,
                   splits: list[str] | None = None, raw: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"title": title, "provider": provider, "id": identifier, "url": url,
                "description": description, "license": license_name, "size_bytes": size_bytes,
                "version": version, "created_at": created, "updated_at": updated,
                "splits": splits or [], "metadata_status": "provider_reported", "raw": raw or {}}

    def _huggingface(self, query: str) -> list[dict[str, Any]]:
        data = self.transport(f"https://huggingface.co/api/datasets?search={quote(query)}&limit=20", self.timeout, None)
        return [self._normalize("huggingface", x.get("id", ""), "https://huggingface.co/datasets/" + x.get("id", ""),
                identifier=x.get("id"), description=x.get("description"), license_name=(x.get("cardData") or {}).get("license"),
                version=x.get("sha"), updated=x.get("lastModified"),
                splits=sorted({str(split.get("name") or split.get("split") or "")
                               for config in ((x.get("cardData") or {}).get("configs") or [])
                               for split in (config.get("data", []) + config.get("data_files", []))
                               if split.get("name") or split.get("split")}), raw=x) for x in data]

    def _zenodo(self, query: str) -> list[dict[str, Any]]:
        data = self.transport(f"https://zenodo.org/api/records?q={quote(query)}&size=20", self.timeout, None)
        out = []
        for hit in data.get("hits", {}).get("hits", []):
            meta = hit.get("metadata", {})
            files = hit.get("files", [])
            size = sum(int(f.get("size") or 0) for f in files)
            out.append(self._normalize("zenodo", meta.get("title", ""), hit.get("links", {}).get("html"),
                identifier=str(hit.get("id")), description=meta.get("description"),
                license_name=(meta.get("license") or {}).get("id"), size_bytes=size,
                version=meta.get("version"), created=meta.get("publication_date"), updated=meta.get("updated"), raw=hit))
        return out

    def _openml(self, query: str) -> list[dict[str, Any]]:
        data = self.transport(f"https://www.openml.org/api/v1/json/data/list/data_name/{quote(query)}", self.timeout, None)
        items = data.get("data", {}).get("dataset", [])
        if isinstance(items, dict): items = [items]
        return [self._normalize("openml", x.get("name", ""), f"https://www.openml.org/d/{x.get('did')}",
                identifier=str(x.get("did")), description=x.get("description"), license_name=x.get("licence"),
                size_bytes=int(x["size"]) if str(x.get("size", "")).isdigit() else None,
                version=str(x.get("version")) if x.get("version") else None,
                created=x.get("upload_date"), updated=x.get("update_date"), raw=x) for x in items]

    def _kaggle(self, query: str) -> list[dict[str, Any]]:
        if not self.kaggle_username or not self.kaggle_key:
            raise RuntimeError("Kaggle search requires kaggle_username and kaggle_key")
        import base64
        token = base64.b64encode(f"{self.kaggle_username}:{self.kaggle_key}".encode()).decode()
        data = self.transport(f"https://www.kaggle.com/api/v1/datasets/list?search={quote(query)}", self.timeout,
                              {"Authorization": f"Basic {token}"})
        return [self._normalize("kaggle", x.get("title", ""), f"https://www.kaggle.com/datasets/{x.get('ref')}",
                identifier=x.get("ref"), description=x.get("subtitle"), license_name=x.get("licenseName"),
                size_bytes=int(x["totalBytes"]) if x.get("totalBytes") is not None else None,
                updated=x.get("lastUpdated"), raw=x) for x in data]

    def _datacite(self, query: str) -> list[dict[str, Any]]:
        data = self.transport(f"https://api.datacite.org/dois?query={quote(query)}&page[size]=20", self.timeout, None)
        out = []
        for item in data.get("data", []):
            attr = item.get("attributes", {})
            title = ((attr.get("titles") or [{}])[0]).get("title", "")
            out.append(self._normalize("datacite", title, attr.get("url"), identifier=attr.get("doi"),
                description=((attr.get("descriptions") or [{}])[0]).get("description"),
                license_name=((attr.get("rightsList") or [{}])[0]).get("rightsIdentifier"),
                version=attr.get("version"), created=attr.get("created"), updated=attr.get("updated"), raw=attr))
        return out

    def search(self, query: str, providers: tuple[str, ...] = PROVIDERS) -> dict[str, Any]:
        if not query.strip(): raise ValueError("query must not be empty")
        methods = {"huggingface": self._huggingface, "zenodo": self._zenodo, "openml": self._openml,
                   "kaggle": self._kaggle, "datacite": self._datacite}
        unknown = set(providers) - set(methods)
        if unknown: raise ValueError(f"Unknown providers: {sorted(unknown)}")
        results, statuses = [], {}
        for name in providers:
            try:
                def retryable(exc):
                    return (isinstance(exc, HTTPError) and (exc.code == 429 or 500 <= exc.code < 600)) or isinstance(exc, URLError)
                def retry_after(exc):
                    return exc.headers.get("Retry-After") if isinstance(exc, HTTPError) else None
                items = self.retry_policies[name].run(lambda: methods[name](query), retryable=retryable, retry_after=retry_after)
                results.extend(items)
                statuses[name] = {"status": "success", "count": len(items)}
            except Exception as exc:
                statuses[name] = {"status": "error", "error": str(exc)}
        return {"query": query, "results": results, "provider_status": statuses}

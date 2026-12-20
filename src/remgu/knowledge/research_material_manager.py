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

class ResearchMaterialManager:
    """Manage shared research materials without changing experiment storage."""

    def __init__(self, base_path: str | Path = ".research") -> None:
        self.base_path = Path(base_path)
        self.root = self.base_path / "discovery"
        self.materials = self.root / "materials"
        self.sessions = self.root / "sessions"
        self.cache = self.root / "cache"

    def initialize(self) -> None:
        for path in (self.materials, self.sessions, self.cache):
            path.mkdir(parents=True, exist_ok=True)

    def _path(self, material_id: str) -> Path:
        return self.materials / f"{_slug(material_id)}.yaml"

    def get(self, material_id: str) -> dict[str, Any] | None:
        path = self._path(material_id)
        if not path.exists():
            return None
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None

    def list(self, material_type: str | None = None) -> list[dict[str, Any]]:
        if material_type and material_type not in MATERIAL_TYPES:
            raise ValueError(f"Unsupported material type: {material_type}")
        result = []
        if not self.materials.exists():
            return result
        for path in sorted(self.materials.glob("*.yaml")):
            item = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(item, dict) and (material_type is None or item.get("type") == material_type):
                result.append(item)
        return result

    def register(self, material_type: str, title: str, *, material_id: str | None = None,
                 text: str | None = None, authors: list[str] | None = None,
                 year: int | None = None, doi: str | None = None, url: str | None = None,
                 source_ids: dict[str, str] | None = None, abstract: str | None = None,
                 representation_type: str = "url", source: str = "manual",
                 provenance: dict[str, Any] | None = None, visibility: str = "private",
                 overwrite: bool = False) -> dict[str, Any]:
        if material_type not in MATERIAL_TYPES:
            raise ValueError(f"Unsupported material type: {material_type}")
        if not title.strip():
            raise ValueError("title must not be empty")
        self.initialize()
        normalized_doi = (doi or "").strip().lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        normalized_ids = {str(key): str(value) for key, value in (source_ids or {}).items() if value}
        if normalized_doi:
            normalized_ids.setdefault("doi", normalized_doi)
        if material_type == "paper":
            for existing in self.list("paper"):
                existing_ids = existing.get("source_ids") or {}
                same_identifier = any(existing_ids.get(key) == value for key, value in normalized_ids.items())
                same_doi = normalized_doi and (existing.get("doi") or "").lower() == normalized_doi
                same_url = url and url in {existing.get("url"), *[rep.get("url") or rep.get("source_url") for rep in existing.get("representations", [])]}
                same_title = existing.get("title", "").casefold() == title.casefold() and existing.get("year") == year
                if same_identifier or same_doi or same_url or (not normalized_doi and not normalized_ids and same_title):
                    changed = False
                    if url:
                        existing = self.add_representation(existing["id"], url, representation_type)
                        if not existing.get("url"):
                            existing["url"] = url
                            changed = True
                    for key, value in (("doi", normalized_doi or None), ("abstract", abstract), ("year", year)):
                        if value and not existing.get(key):
                            existing[key] = value
                            changed = True
                    if not existing.get("source_ids") and normalized_ids:
                        existing["source_ids"] = normalized_ids
                        changed = True
                    elif normalized_ids:
                        merged = {**existing.get("source_ids", {}), **normalized_ids}
                        if merged != existing.get("source_ids"):
                            existing["source_ids"] = merged
                            changed = True
                    if changed:
                        existing["updated_at"] = _now()
                        self._write(existing)
                    return existing
        mid = _slug(material_id or (normalized_doi.replace("/", "-") if normalized_doi else title))
        path = self._path(mid)
        if path.exists() and not overwrite:
            raise FileExistsError(f"Research material already exists: {mid}")
        now = _now()
        item = {
            "id": mid, "type": material_type, "title": title.strip(),
            "authors": list(authors or []), "year": year,
            "doi": normalized_doi or None, "source_ids": normalized_ids,
            "url": url, "text": text, "abstract": abstract,
            "representations": [], "links": [], "provenance": {
                "source": source, "method": "manual" if source == "manual" else "import",
                "acquired_at": now, "review_status": "accepted",
                **(provenance or {}),
            },
            "visibility": visibility, "schema_version": 1,
            "created_at": now, "updated_at": now,
        }
        if url:
            item["representations"].append(self._representation(url, representation_type))
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(item, allow_unicode=True, sort_keys=False), encoding="utf-8")
        tmp.replace(path)
        return item

    @staticmethod
    def _representation(source: str, kind: str, *, license_name: str | None = None, available: bool | None = None) -> dict[str, Any]:
        parsed = urlparse(source)
        is_remote = parsed.scheme in {"http", "https"}
        local = Path(source).expanduser() if not is_remote and kind in {"file", "pdf", "html", "text", "markdown"} else None
        checksum = None
        if local and local.is_file():
            digest = sha256()
            with local.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            checksum = digest.hexdigest()
        return {"id": sha256(source.encode("utf-8")).hexdigest()[:16],
                "type": kind, "url" if is_remote else ("path" if kind == "file" else "url"): source,
                "source_url": source if is_remote else None,
                "acquired_at": _now(), "sha256": checksum, "license": license_name,
                "available": (local.is_file() if local else available),
                "extraction_status": "not_started"}

    def add_representation(self, material_id: str, source: str, kind: str | None = None, *,
                           license_name: str | None = None, available: bool | None = None) -> dict[str, Any]:
        item = self.get(material_id)
        if item is None:
            raise KeyError(f"Research material not found: {material_id}")
        kind = kind or ("file" if Path(source).expanduser().is_file() else "url")
        if kind not in {"file", "url", "text", "html", "pdf", "markdown", "bibtex", "ris"}:
            raise ValueError(f"Unsupported representation type: {kind}")
        representation = self._representation(source, kind, license_name=license_name, available=available)
        if not any(x.get("id") == representation["id"] for x in item.get("representations", [])):
            item.setdefault("representations", []).append(representation)
            item["updated_at"] = _now()
            self._write(item)
        return item

    def _write(self, item: dict[str, Any]) -> None:
        path = self._path(str(item["id"]))
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(item, allow_unicode=True, sort_keys=False), encoding="utf-8")
        tmp.replace(path)

    def save_session(self, session: dict[str, Any]) -> Path:
        self.initialize()
        sid = _slug(str(session.get("id") or f"search-{int(time.time())}"))
        session["id"] = sid
        path = self.sessions / f"{sid}.yaml"
        path.write_text(yaml.safe_dump(session, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return path

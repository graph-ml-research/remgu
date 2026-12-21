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


class ResearchMaterialManager:
    """Manage shared research materials without changing experiment storage."""

    @staticmethod
    def _now() -> str:
        """Now.
        
        Returns:
            str: The str produced by this operation: now.
        """
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _slug(value: str) -> str:
        """Slug.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str: The str produced by this operation: slug.
        """
        value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-.")
        if not value:
            raise ValueError("ID must contain letters or digits")
        return value

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Init.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.root = self.base_path / "discovery"
        self.materials = self.root / "materials"
        self.sessions = self.root / "sessions"
        self.cache = self.root / "cache"

    def initialize(self) -> None:
        """Initialize.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        for path in (self.materials, self.sessions, self.cache):
            path.mkdir(parents=True, exist_ok=True)

    def _path(self, material_id: str) -> Path:
        """Path.
        
        Args:
            material_id: material id value used by this operation.
        
        Returns:
            Path: The Path produced by this operation: path.
        """
        return self.materials / f"{self._slug(material_id)}.yaml"

    def get(self, material_id: str) -> dict[str, Any] | None:
        """Get.
        
        Args:
            material_id: material id value used by this operation.
        
        Returns:
            dict[str, Any] | None: The dict[str, Any] | None produced by this operation: get.
        """
        path = self._path(material_id)
        if not path.exists():
            return None
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None

    def list(self, material_type: str | None = None) -> list[dict[str, Any]]:
        """List.
        
        Args:
            material_type: material type value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: list.
        """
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
        """Register.
        
        Args:
            material_type: material type value used by this operation.
            title: title value used by this operation.
            material_id: material id value used by this operation.
            text: Text content to process.
            authors: authors value used by this operation.
            year: year value used by this operation.
            doi: doi value used by this operation.
            url: URL of the remote resource.
            source_ids: source ids value used by this operation.
            abstract: abstract value used by this operation.
            representation_type: representation type value used by this operation.
            source: source value used by this operation.
            provenance: provenance value used by this operation.
            visibility: visibility value used by this operation.
            overwrite: overwrite value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: register.
        """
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
                        existing["updated_at"] = self._now()
                        self._write(existing)
                    return existing
        mid = self._slug(material_id or (normalized_doi.replace("/", "-") if normalized_doi else title))
        path = self._path(mid)
        if path.exists() and not overwrite:
            raise FileExistsError(f"Research material already exists: {mid}")
        now = self._now()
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
        """Representation.
        
        Args:
            source: source value used by this operation.
            kind: kind value used by this operation.
            license_name: license name value used by this operation.
            available: available value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: representation.
        """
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
                "acquired_at": ResearchMaterialManager._now(), "sha256": checksum, "license": license_name,
                "available": (local.is_file() if local else available),
                "extraction_status": "not_started"}

    def add_representation(self, material_id: str, source: str, kind: str | None = None, *,
                           license_name: str | None = None, available: bool | None = None) -> dict[str, Any]:
        """Add representation.
        
        Args:
            material_id: material id value used by this operation.
            source: source value used by this operation.
            kind: kind value used by this operation. Optional; defaults to the configured value.
            license_name: license name value used by this operation.
            available: available value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: add representation.
        """
        item = self.get(material_id)
        if item is None:
            raise KeyError(f"Research material not found: {material_id}")
        kind = kind or ("file" if Path(source).expanduser().is_file() else "url")
        if kind not in {"file", "url", "text", "html", "pdf", "markdown", "bibtex", "ris"}:
            raise ValueError(f"Unsupported representation type: {kind}")
        representation = self._representation(source, kind, license_name=license_name, available=available)
        if not any(x.get("id") == representation["id"] for x in item.get("representations", [])):
            item.setdefault("representations", []).append(representation)
            item["updated_at"] = self._now()
            self._write(item)
        return item

    def _write(self, item: dict[str, Any]) -> None:
        """Write.
        
        Args:
            item: item value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        path = self._path(str(item["id"]))
        tmp = path.with_suffix(".yaml.tmp")
        tmp.write_text(yaml.safe_dump(item, allow_unicode=True, sort_keys=False), encoding="utf-8")
        tmp.replace(path)

    def save_session(self, session: dict[str, Any]) -> Path:
        """Save session.
        
        Args:
            session: session value used by this operation.
        
        Returns:
            Path: The Path produced by this operation: save session.
        """
        self.initialize()
        sid = self._slug(str(session.get("id") or f"search-{int(time.time())}"))
        session["id"] = sid
        path = self.sessions / f"{sid}.yaml"
        path.write_text(yaml.safe_dump(session, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return path

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Idempotent CSV ingestion for research paper metadata."""
from __future__ import annotations
import csv
import hashlib
from pathlib import Path
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class PaperCsvImporter:
    """Import paper rows while preserving unmapped source columns."""

    DEFAULT_MAPPING = {"title": "title", "authors": "authors", "year": "year", "url": "url", "topic": "topic", "complexity": "complexity", "metric": "metric", "result": "result", "comments": "comments"}

    def __init__(self, store: KnowledgeStore) -> None:
        """Create an importer bound to a knowledge store."""
        self.store = store

    def import_file(self, source: str | Path, mapping: dict[str, str] | None = None) -> dict[str, int]:
        """Import rows; mapping keys are canonical fields and values are CSV headers."""
        mapping = mapping or self.DEFAULT_MAPPING
        counts = {"created": 0, "skipped": 0}
        with Path(source).open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise ValueError("CSV has no header row")
            for row in reader:
                title = (row.get(mapping.get("title", "title")) or "").strip()
                if not title:
                    counts["skipped"] += 1
                    continue
                url = (row.get(mapping.get("url", "url")) or "").strip()
                identity = url or title.casefold()
                digest = hashlib.sha1(identity.encode("utf-8")).hexdigest()[:12]
                entity_id = f"paper-{digest}"
                if self.store.get("paper", entity_id):
                    counts["skipped"] += 1
                    continue
                known_headers = set(mapping.values())
                extra = {key: value for key, value in row.items() if key not in known_headers and value not in (None, "")}
                authors_raw = row.get(mapping.get("authors", "authors"), "") or ""
                year_raw = row.get(mapping.get("year", "year"), "") or ""
                try:
                    year: int | None = int(year_raw) if year_raw.strip() else None
                except ValueError:
                    year = None
                    extra["source_year"] = year_raw
                entity: dict[str, Any] = {"id": entity_id, "type": "paper", "title": title,
                    "authors": [part.strip() for part in authors_raw.split(";") if part.strip()],
                    "year": year, "url": url or None, "abstract": None, "extra": extra,
                    "source": {"type": "csv", "file_name": Path(source).name}}
                for field in ("topic", "complexity", "metric", "result", "comments"):
                    value = row.get(mapping.get(field, field), "")
                    if value:
                        entity[field] = value
                self.store.save(entity)
                counts["created"] += 1
        return counts

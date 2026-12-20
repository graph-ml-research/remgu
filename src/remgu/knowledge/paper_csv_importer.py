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
    """Import paper rows, preserve unmapped source columns and create Markdown files."""

    DEFAULT_MAPPING = {"title": "title", "authors": "authors", "year": "year", "url": "url",
                       "topic": "topic", "complexity": "complexity", "metric": "metric",
                       "result": "result", "comments": "comments"}

    def __init__(self, store: KnowledgeStore) -> None:
        """Create an importer bound to a knowledge store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def import_file(self, source: str | Path, mapping: dict[str, str] | None = None) -> dict[str, int]:
        """Import rows; mapping keys are canonical fields and values are source CSV headers.
        
        Args:
            source: source value used by this operation.
            mapping: mapping value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, int]: The dict[str, int] produced by this operation: import rows; mapping keys are canonical fields and values are source CSV headers.
        """
        mapping = dict(mapping or self.DEFAULT_MAPPING)
        source_path = Path(source)
        counts = {"created": 0, "skipped": 0}
        with source_path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise ValueError("CSV has no header row")
            title_header = mapping.get("title", "title")
            if title_header not in reader.fieldnames:
                raise ValueError(f"CSV is missing required title column: {title_header}")
            existing_papers = self.store.list("paper")
            existing_dois = {str(item.get("doi", "")).casefold() for item in existing_papers if item.get("doi")}
            existing_urls = {str(item.get("url", "")).casefold() for item in existing_papers if item.get("url")}
            existing_titles = {
                " ".join(str(item.get("title", "")).casefold().split())
                for item in existing_papers if not item.get("doi") and not item.get("url")
            }
            for row_number, row in enumerate(reader, start=2):
                title = (row.get(mapping.get("title", "title")) or "").strip()
                if not title:
                    counts["skipped"] += 1
                    continue
                url = (row.get(mapping.get("url", "url")) or "").strip()
                doi = (row.get(mapping.get("doi", "doi")) or "").strip() if mapping.get("doi", "doi") in row else ""
                identity = doi.casefold() or url.casefold() or " ".join(title.casefold().split())
                digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16]
                entity_id = f"paper-{digest}"
                normalized_title = " ".join(title.casefold().split())
                duplicate = (
                    bool(doi) and doi.casefold() in existing_dois
                    or bool(url) and url.casefold() in existing_urls
                    or not doi and not url and normalized_title in existing_titles
                )
                if self.store.get("paper", entity_id) or duplicate:
                    counts["skipped"] += 1
                    continue
                known_headers = set(mapping.values())
                if mapping.get("doi", "doi") in row:
                    known_headers.add(mapping.get("doi", "doi"))
                extra = {key: value for key, value in row.items()
                         if key not in known_headers and value not in (None, "")}
                authors_raw = row.get(mapping.get("authors", "authors"), "") or ""
                year_raw = row.get(mapping.get("year", "year"), "") or ""
                try:
                    year: int | None = int(year_raw.strip()) if year_raw.strip() else None
                except ValueError:
                    year = None
                    extra["source_year"] = year_raw
                authors = ([part.strip() for part in authors_raw.split(";") if part.strip()]
                           if ";" in authors_raw else ([authors_raw.strip()] if authors_raw.strip() else []))
                entity: dict[str, Any] = {
                    "id": entity_id, "type": "paper", "title": title, "authors": authors,
                    "year": year, "doi": doi or None, "url": url or None, "abstract": None,
                    "extra": extra, "source": {"type": "csv", "file_name": source_path.name,
                                               "row": row_number},
                    "provenance": {"source_type": "csv", "source_id": source_path.name,
                                   "source_row": row_number, "created_by": "importer",
                                   "review_status": "accepted"},
                    "schema_version": 2,
                }
                for field in ("topic", "complexity", "metric", "result"):
                    value = row.get(mapping.get(field, field), "")
                    if value:
                        entity[field] = value
                researcher_comment = row.get(mapping.get("comments", "comments"), "") or ""
                if researcher_comment.strip():
                    comment_id = f"comment-{digest}-csv"
                    entity["comments"] = [comment_id]
                self.store.save(entity)
                if researcher_comment.strip() and self.store.get("comment", comment_id) is None:
                    self.store.save({
                        "id": comment_id, "type": "comment", "text": researcher_comment.strip(),
                        "paper_id": entity_id, "visibility": "private",
                        "provenance": {"source_type": "csv", "source_id": source_path.name,
                                       "source_row": row_number, "created_by": "importer",
                                       "review_status": "accepted"},
                    })
                if not doi and not url:
                    existing_titles.add(normalized_title)
                if doi:
                    existing_dois.add(doi.casefold())
                if url:
                    existing_urls.add(url.casefold())
                counts["created"] += 1
        return counts

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Dependency-free BibTeX and RIS import for Research Discovery."""
from __future__ import annotations
from pathlib import Path
from typing import Any
import re
import csv


class BibliographyImporter:
    """Parse common BibTeX and RIS records into neutral candidate dictionaries."""

    @staticmethod
    def parse(path: str | Path) -> list[dict[str, Any]]:
        """Parse.
        
        Args:
            path: Filesystem path used by the operation.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: parse.
        """
        source = Path(path)
        text = source.read_text(encoding="utf-8-sig")
        suffix = source.suffix.lower()
        if suffix == ".ris":
            return BibliographyImporter.parse_ris(text)
        if suffix in {".bib", ".bibtex"}:
            return BibliographyImporter.parse_bibtex(text)
        if suffix == ".csv":
            return BibliographyImporter.parse_csv(text)
        raise ValueError("Supported bibliography formats: .bib, .bibtex, .ris, .csv")

    @staticmethod
    def parse_ris(text: str) -> list[dict[str, Any]]:
        """Parse ris.
        
        Args:
            text: Text content to process.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: parse ris.
        """
        records, current = [], {}
        for raw in text.splitlines():
            line = raw.strip()
            if line == "ER  -":
                if current:
                    records.append(BibliographyImporter._normalize(current))
                    current = {}
                continue
            match = re.match(r"^([A-Z0-9]{2})  - (.*)$", line)
            if not match:
                continue
            tag, value = match.groups()
            if tag in {"AU", "A1"}:
                current.setdefault("authors", []).append(value)
            else:
                current.setdefault(tag, value)
        if current:
            records.append(BibliographyImporter._normalize(current))
        return records

    @staticmethod
    def parse_bibtex(text: str) -> list[dict[str, Any]]:
        """Parse bibtex.
        
        Args:
            text: Text content to process.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: parse bibtex.
        """
        records = []
        # Entry extraction is brace-aware, so nested braces in titles are retained.
        for match in re.finditer(r"@(\w+)\s*\{\s*([^,]+)\s*,", text):
            start = match.end()
            depth, quote, escaped, end = 1, False, False, None
            for index in range(start, len(text)):
                char = text[index]
                if escaped:
                    escaped = False
                elif char == "\\\\":
                    escaped = True
                elif char == '"':
                    quote = not quote
                elif not quote and char == "{":
                    depth += 1
                elif not quote and char == "}":
                    depth -= 1
                    if depth == 0:
                        end = index
                        break
            if end is None:
                continue
            fields = {}
            body = text[start:end]
            for field in re.finditer(r"(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"(?:[^\"\\]|\\.)*\"|[^,\n]+)", body, re.S):
                key, value = field.groups()
                value = value.strip()
                if value.startswith("{") and value.endswith("}"):
                    value = value[1:-1]
                elif value.startswith('"') and value.endswith('"'):
                    value = value[1:-1]
                value = value.replace("\\&", "&")
                fields[key.lower()] = value
            fields["ENTRYTYPE"] = match.group(1)
            fields["ID"] = match.group(2).strip()
            records.append(BibliographyImporter._normalize(fields))
        return records


    @staticmethod
    def _pick(record: dict[str, Any], *keys: str) -> Any:
        """Return the first non-empty value among candidate record keys.

        Args:
            record: Bibliography fields to inspect.
            *keys: Candidate field names in priority order.

        Returns:
            Any: First matching non-empty field value, or None.
        """
        return next((record[key] for key in keys if record.get(key)), None)

    @staticmethod
    def parse_csv(text: str) -> list[dict[str, Any]]:
        """Import common ResearchRabbit/Scholar CSV export columns.
        
        Args:
            text: Text content to process.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: import common ResearchRabbit/Scholar CSV export columns.
        """
        rows = csv.DictReader(text.splitlines())
        output = []
        for row in rows:
            normalized = {str(key or "").strip().casefold(): value for key, value in row.items()}
            authors = BibliographyImporter._pick(normalized, "authors", "author", "authors list") or ""
            output.append(BibliographyImporter._normalize({
                "title": BibliographyImporter._pick(normalized, "title", "paper title", "name"), "author": authors,
                "year": BibliographyImporter._pick(normalized, "year", "publication year", "date"), "doi": BibliographyImporter._pick(normalized, "doi", "doi url"),
                "url": BibliographyImporter._pick(normalized, "url", "link", "paper url"), "abstract": BibliographyImporter._pick(normalized, "abstract", "summary"),
                "ID": BibliographyImporter._pick(normalized, "id", "paper id", "key")
            }))
        return output

    @staticmethod
    def _normalize(record: dict[str, Any]) -> dict[str, Any]:
        """Normalize.
        
        Args:
            record: record value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: normalize.
        """
        authors = record.get("authors") or record.get("author") or ""
        if isinstance(authors, str):
            authors = [x.strip() for x in re.split(r"\s+and\s+|;", authors) if x.strip()]
        year = BibliographyImporter._pick(record, "PY", "Y1", "year")
        year_match = re.search(r"\d{4}", str(year)) if year else None
        return {
            "title": BibliographyImporter._pick(record, "TI", "T1", "title") or "Untitled publication",
            "authors": authors,
            "year": int(year_match.group()) if year_match else None,
            "doi": BibliographyImporter._pick(record, "DO", "DOI", "doi"),
            "url": BibliographyImporter._pick(record, "UR", "URL", "url"),
            "abstract": BibliographyImporter._pick(record, "AB", "N2", "abstract"),
            "source": "bibliography_import",
            "external_record_id": BibliographyImporter._pick(record, "ID"),
        }

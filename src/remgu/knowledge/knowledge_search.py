# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Deterministic lexical and graph-neighbourhood retrieval."""
from __future__ import annotations
import re
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class KnowledgeSearch:
    """Search knowledge records by text, aliases and explicit relations."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind search to the canonical store."""
        self.store = store

    @staticmethod
    def _tokens(value: str) -> set[str]:
        """Extract normalized alphanumeric tokens."""
        return set(re.findall(r"[\w-]+", value.casefold()))

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Return records ranked by token overlap with their textual fields."""
        terms = self._tokens(query)
        ranked = []
        for entity in self.store.list():
            searchable = " ".join(str(entity.get(key, "")) for key in ("id", "name", "title", "text", "definition", "abstract", "aliases", "topic", "comments"))
            tokens = self._tokens(searchable)
            score = len(terms & tokens)
            if score:
                ranked.append((score, str(entity.get("id", "")), entity))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in ranked[:max(0, limit)]]

    def context(self, query: str, limit: int = 30) -> dict[str, list[dict[str, Any]]]:
        """Return compact relevant records grouped by type for prompt construction."""
        results = self.search(query, limit)
        grouped: dict[str, list[dict[str, Any]]] = {}
        ids = {str(item.get("id")) for item in results}
        for item in results:
            grouped.setdefault(str(item.get("type")), []).append(item)
        for relation in self.store.list("relation"):
            if relation.get("source") in ids or relation.get("target") in ids:
                grouped.setdefault("relation", []).append(relation)
        return grouped

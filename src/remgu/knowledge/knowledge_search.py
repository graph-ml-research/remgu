# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Dependency-free lexical search and bounded graph-aware ontology retrieval."""
from __future__ import annotations
import re
from typing import Any
import yaml
from remgu.knowledge.knowledge_store import KnowledgeStore


class KnowledgeSearch:
    """Search knowledge records by text, aliases, paper notes and explicit relations."""

    SEARCH_FIELDS = ("id", "name", "title", "text", "definition", "abstract", "topic",
                     "authors", "aliases", "extra", "summary", "problem", "motivation",
                     "contributions", "comments", "source", "latex")

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind search to the canonical store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    @staticmethod
    def _tokens(value: str) -> set[str]:
        """Extract normalized Unicode word tokens.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            set[str]: The set[str] produced by this operation: extract normalized Unicode word tokens.
        """
        return set(re.findall(r"[\w-]+", value.casefold(), flags=re.UNICODE))

    def _searchable_text(self, entity: dict[str, Any], include_private: bool = True) -> str:
        """Collect searchable scalar/list values and paper Markdown without dumping objects.
        
        Args:
            entity: entity value used by this operation.
            include_private: include private value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: collect searchable scalar/list values and paper Markdown without dumping objects.
        """
        values = []
        for field in self.SEARCH_FIELDS:
            value = entity.get(field)
            if value is not None:
                if isinstance(value, (str, int, float)):
                    values.append(str(value))
                elif isinstance(value, list):
                    values.extend(str(item) for item in value)
                elif isinstance(value, dict):
                    values.extend(str(item) for item in value.values() if isinstance(item, (str, int, float)))
        if entity.get("type") == "paper" and (
            include_private or entity.get("notes_visibility", "private") in {"shared", "public"}
        ):
            path = self.store.entity_path("paper", str(entity.get("id"))).with_name("paper.md")
            if path.exists():
                values.append(path.read_text(encoding="utf-8"))
        return " ".join(values)

    def search(self, query: str, limit: int = 20, entity_type: str | None = None,
               include_private: bool = True) -> list[dict[str, Any]]:
        """Return lexical matches ranked by exact phrase, token overlap and field coverage.
        
        Args:
            query: Search query to execute.
            limit: Maximum number of items or characters to process. Optional; defaults to the configured value.
            entity_type: entity type value used by this operation. Optional; defaults to the configured value.
            include_private: include private value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: Lexical matches ranked by exact phrase, token overlap and field coverage.
        """
        if limit < 0:
            raise ValueError("limit cannot be negative")
        terms = self._tokens(query)
        if not terms:
            return []
        phrase = query.casefold().strip()
        ranked = []
        for entity in self.store.list(entity_type):
            if not include_private and entity.get("visibility", "shared") == "private":
                continue
            searchable = self._searchable_text(entity, include_private)
            tokens = self._tokens(searchable)
            overlap = len(terms & tokens)
            if overlap:
                phrase_bonus = 3 if phrase and phrase in searchable.casefold() else 0
                coverage = overlap / max(1, len(terms))
                score = phrase_bonus + overlap + coverage
                ranked.append((score, str(entity.get("id", "")), entity))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [item[2] for item in ranked[:limit]]

    def context(self, query: str, limit: int = 30, max_chars: int = 12000,
                include_private: bool = True) -> dict[str, list[dict[str, Any]]]:
        """Return compact, ranked context with one-hop relations under a character budget.
        
        Args:
            query: Search query to execute.
            limit: Maximum number of items or characters to process. Optional; defaults to the configured value.
            max_chars: max chars value used by this operation. Optional; defaults to the configured value.
            include_private: include private value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, list[dict[str, Any]]]: Compact, ranked context with one-hop relations under a character budget.
        """
        if limit < 0 or max_chars < 1:
            raise ValueError("limit and max_chars must be positive")
        results = self.search(query, limit, include_private=include_private)
        selected: list[dict[str, Any]] = []
        selected_ids: set[str] = set()
        used = 0
        for item in results:
            compact = self._compact(item)
            rendered = yaml.safe_dump(compact, allow_unicode=True, sort_keys=False)
            if used + len(rendered) > max_chars and selected:
                continue
            if len(rendered) > max_chars:
                compact = {"id": item.get("id"), "type": item.get("type"),
                           "name": item.get("name", item.get("title", "")),
                           "text": str(item.get("text", item.get("abstract", "")))[:max(100, max_chars // 4)]}
                rendered = yaml.safe_dump(compact, allow_unicode=True, sort_keys=False)
            if used + len(rendered) <= max_chars:
                selected.append(compact)
                selected_ids.add(str(item.get("id")))
                used += len(rendered)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in selected:
            grouped.setdefault(str(item.get("type")), []).append(item)
        for relation in self.store.list("relation"):
            if not include_private and relation.get("visibility", "shared") == "private":
                continue
            if relation.get("source") in selected_ids or relation.get("target") in selected_ids:
                compact = self._compact(relation)
                rendered = yaml.safe_dump(compact, allow_unicode=True, sort_keys=False)
                if used + len(rendered) <= max_chars:
                    grouped.setdefault("relation", []).append(compact)
                    used += len(rendered)
        return grouped

    @staticmethod
    def _compact(entity: dict[str, Any]) -> dict[str, Any]:
        """Remove storage metadata while preserving useful retrieval fields.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: remove storage metadata while preserving useful retrieval fields.
        """
        fields = ("id", "type", "name", "title", "text", "definition", "aliases",
                  "predicate", "source", "target", "paper_id", "concept_ids",
                  "related_papers", "related_ideas", "applies_to", "visibility")
        return {key: entity[key] for key in fields if key in entity}

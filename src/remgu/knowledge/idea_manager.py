# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Researcher-authored idea creation and applicability filtering."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class IdeaManager:
    """Manage canonical researcher ideas without requiring an LLM."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind idea operations to a canonical knowledge store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def create(self, text: str, visibility: str = "private", author_id: str | None = None,
               people: list[str] | None = None, projects: list[str] | None = None,
               source: dict[str, Any] | None = None, related_ideas: list[str] | None = None,
               related_papers: list[str] | None = None, related_concepts: list[str] | None = None,
               related_methods: list[str] | None = None, hypotheses: list[str] | None = None,
               experiments: list[str] | None = None) -> str:
        """Create one idea with independent visibility and applicability metadata.
        
        Args:
            text: Text content to process.
            visibility: visibility value used by this operation. Optional; defaults to the configured value.
            author_id: author id value used by this operation. Optional; defaults to the configured value.
            people: people value used by this operation. Optional; defaults to the configured value.
            projects: projects value used by this operation. Optional; defaults to the configured value.
            source: source value used by this operation. Optional; defaults to the configured value.
            related_ideas: related ideas value used by this operation. Optional; defaults to the configured value.
            related_papers: related papers value used by this operation. Optional; defaults to the configured value.
            related_concepts: related concepts value used by this operation. Optional; defaults to the configured value.
            related_methods: related methods value used by this operation. Optional; defaults to the configured value.
            hypotheses: hypotheses value used by this operation. Optional; defaults to the configured value.
            experiments: experiments value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: create one idea with independent visibility and applicability metadata.
        """
        if visibility not in {"private", "shared", "public"}:
            raise ValueError(f"Invalid visibility: {visibility}")
        if not text.strip():
            raise ValueError("Idea text cannot be empty")
        number = max([int(str(item.get("id", "idea-000")).split("-")[-1])
                      for item in self.store.list("idea")
                      if str(item.get("id", "")).split("-")[-1].isdigit()] or [0]) + 1
        entity_id = f"idea-{number:03d}"
        entity = {"id": entity_id, "type": "idea", "text": text.strip(), "visibility": visibility,
                  "status": "active", "applies_to": {"people": list(people or []),
                  "projects": list(projects or []), "related_ideas": list(related_ideas or [])},
                  "created_at": datetime.now(timezone.utc).isoformat(),
                  "provenance": {"created_by": "researcher", "review_status": "accepted"}}
        for run_id in experiments or []:
            if Path(str(run_id)).name != str(run_id) or str(run_id) in {"", ".", ".."}:
                raise ValueError(f"Invalid ReMgu run ID: {run_id}")
        for field, values in (
            ("related_papers", related_papers), ("related_concepts", related_concepts),
            ("related_methods", related_methods), ("hypotheses", hypotheses),
            ("experiments", experiments),
        ):
            if values:
                entity[field] = list(values)
        if author_id:
            entity["author_id"] = author_id
        if source:
            entity["source"] = source
        self.store.save(entity)
        return entity_id

    def list(self, person: str | None = None, project: str | None = None,
             related_to: str | None = None) -> list[dict[str, Any]]:
        """Return ideas filtered by independent people/project/idea applicability.
        
        Args:
            person: person value used by this operation. Optional; defaults to the configured value.
            project: project value used by this operation. Optional; defaults to the configured value.
            related_to: related to value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: Ideas filtered by independent people/project/idea applicability.
        """
        result = []
        for entity in self.store.list("idea"):
            applies = entity.get("applies_to", {}) or {}
            if person and person not in applies.get("people", []):
                continue
            if project and project not in applies.get("projects", []):
                continue
            related = set(applies.get("related_ideas", [])) | set(entity.get("related_ideas", []))
            for field in ("related_papers", "related_concepts", "related_methods", "hypotheses", "experiments"):
                related.update(str(value) for value in (entity.get(field, []) or []))
            if related_to and related_to not in related:
                continue
            result.append(entity)
        return result

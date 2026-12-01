# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Validation of knowledge records and their references."""
from __future__ import annotations
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class KnowledgeValidator:
    """Validate required fields, IDs, visibility and known references."""

    VISIBILITY = {"private", "shared", "public"}
    PREDEFINED_RELATIONS = {"uses", "based_on", "extends", "improves", "alternative_to", "compares_with", "supports", "contradicts", "evaluated_on", "produces", "processes", "inspired_by", "related_to", "applies_to"}

    def __init__(self, store: KnowledgeStore) -> None:
        """Create a validator for a knowledge store."""
        self.store = store

    def validate(self) -> list[str]:
        """Return actionable validation errors; an empty list means valid."""
        entities = self.store.list()
        by_id: dict[str, dict[str, Any]] = {}
        errors: list[str] = []
        for entity in entities:
            entity_id = str(entity.get("id", ""))
            entity_type = str(entity.get("type", ""))
            key = f"{entity_type}:{entity_id}"
            if not entity_id:
                errors.append("Entity without id")
            if entity_id in by_id:
                errors.append(f"Duplicate ID: {entity_id} ({by_id[entity_id].get('type')} and {entity_type})")
            by_id[entity_id] = entity
            if entity_type == "paper" and not entity.get("title"):
                errors.append(f"{key}: paper title is required")
            if entity.get("schema_version", 1) > 1:
                errors.append(f"{key}: unsupported schema_version {entity['schema_version']}")
            visibility = entity.get("visibility")
            if visibility is not None and visibility not in self.VISIBILITY:
                errors.append(f"{key}: invalid visibility {visibility!r}")
        known_ids = {str(item.get("id")) for item in entities}
        for entity in entities:
            key = f"{entity.get('type')}:{entity.get('id')}"
            for field in ("concept_ids", "related_papers", "related_ideas", "experiments", "claims", "comments", "ideas", "hypotheses", "broader", "narrower"):
                values = entity.get(field, []) or []
                if not isinstance(values, list):
                    errors.append(f"{key}: {field} must be a list")
                    continue
                for target in values:
                    if str(target) not in known_ids:
                        errors.append(f"{key}: unresolved {field} reference {target}")
            if entity.get("type") == "relation":
                for field in ("source", "target"):
                    if str(entity.get(field, "")) not in known_ids:
                        errors.append(f"{key}: unresolved relation {field} {entity.get(field)}")
                if entity.get("predicate") not in self.PREDEFINED_RELATIONS:
                    errors.append(f"{key}: unsupported predicate {entity.get('predicate')!r}")
        return errors

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Typed schema rules for canonical research knowledge."""
from __future__ import annotations
from datetime import datetime
from typing import Any


class SchemaRegistry:
    """Describe supported entity types, required fields and relation predicates."""

    VERSION = 2
    TYPES = {"paper", "concept", "instance", "method", "algorithm", "architecture",
             "operator", "formula", "dataset", "metric", "result", "claim", "comment",
             "idea", "hypothesis", "project", "person", "experiment", "relation", "proposal"}
    VISIBILITY = {"private", "shared", "public"}
    REVIEW_STATUSES = {"proposed", "accepted", "rejected", "modified", "unreviewed"}
    REFERENCE_ARRAY_FIELDS = {
        "concept_ids", "broader", "narrower", "related_concepts", "related_papers",
        "related_ideas", "related_methods", "claims", "comments", "ideas", "hypotheses",
        "experiments", "concepts", "instances", "methods", "algorithms", "architectures",
        "operators", "formulas", "datasets", "metrics", "results", "evidence", "relations",
        "papers", "people", "projects", "participants", "members", "related_people",
        "related_projects", "derived_from", "inspired_by", "related_entities",
    }
    PREDICATES = {"uses", "based_on", "extends", "improves", "alternative_to",
                  "compares_with", "supports", "contradicts", "evaluated_on",
                  "produces", "processes", "inspired_by", "related_to", "applies_to"}
    REQUIRED = {
        "paper": ("title", "authors", "year"),
        "concept": ("name",), "instance": ("name", "concept_ids"),
        "method": ("name",), "algorithm": ("name",), "architecture": ("name",),
        "operator": ("name",), "formula": ("name",), "dataset": ("name",),
        "metric": ("name",), "result": (), "claim": ("text", "paper_id"),
        "comment": ("text",), "idea": ("text",), "hypothesis": ("text",),
        "project": ("name",), "person": ("name",), "experiment": ("run_id",),
        "relation": ("source", "predicate", "target"), "proposal": ("status",),
    }

    def validate_entity(self, entity: dict[str, Any]) -> list[str]:
        """Return structural errors for one entity without mutating it.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            list[str]: Structural errors for one entity without mutating it.
        """
        errors: list[str] = []
        entity_type = str(entity.get("type", ""))
        entity_id = str(entity.get("id", ""))
        if entity_type not in self.TYPES:
            errors.append(f"unsupported entity type {entity_type!r}")
            return errors
        if not entity_id:
            errors.append("missing id")
        if not isinstance(entity.get("id"), str):
            errors.append("id must be a string")
        if not isinstance(entity.get("type"), str):
            errors.append("type must be a string")
        for field in ("created_at", "updated_at", "schema_version"):
            if field not in entity:
                errors.append(f"missing common field {field}")
        for field in ("created_at", "updated_at"):
            value = entity.get(field)
            if value is not None and not isinstance(value, (str, datetime)):
                errors.append(f"{field} must be an ISO timestamp or datetime")
        version = entity.get("schema_version", 1)
        if not isinstance(version, int) or version < 1:
            errors.append(f"invalid schema_version {version!r}")
        elif version > self.VERSION:
            errors.append(f"unsupported future schema_version {version}")
        if version >= 2:
            if "visibility" not in entity:
                errors.append("missing common field visibility")
            if "aliases" not in entity:
                errors.append("missing common field aliases")
        visibility = entity.get("visibility")
        if visibility is not None and visibility not in self.VISIBILITY:
            errors.append(f"invalid visibility {visibility!r}")
        aliases = entity.get("aliases", [])
        if not isinstance(aliases, list) or any(not isinstance(alias, str) for alias in aliases):
            errors.append("aliases must be a list of strings")
        for field in self.REQUIRED.get(entity_type, ()):
            if field not in entity or (
                entity[field] is None and not (entity_type == "paper" and field == "year")
            ) or entity[field] == "":
                errors.append(f"missing required field {field}")
        for field in ("name", "title", "text", "description"):
            if field in entity and entity[field] is not None and not isinstance(entity[field], str):
                errors.append(f"{field} must be a string")
        for field in self.REFERENCE_ARRAY_FIELDS:
            if field not in entity:
                continue
            values = entity[field]
            if not isinstance(values, list):
                errors.append(f"{field} must be a list of IDs or typed reference mappings")
                continue
            for index, value in enumerate(values):
                if isinstance(value, str) and value.strip():
                    continue
                if isinstance(value, dict) and any(
                    isinstance(reference, str) and reference.strip()
                    for key, reference in value.items() if key == "id" or key.endswith("_id")
                ):
                    continue
                errors.append(f"{field}[{index}] must be a non-empty ID or typed reference mapping")
        provenance = entity.get("provenance")
        if provenance is not None and not isinstance(provenance, dict):
            errors.append("provenance must be a mapping")
        elif isinstance(provenance, dict):
            status = provenance.get("review_status")
            if status is not None and status not in self.REVIEW_STATUSES:
                errors.append(f"invalid provenance review_status {status!r}")
        if entity_type == "paper":
            if not isinstance(entity.get("authors"), list) or any(
                not isinstance(author, str) for author in entity.get("authors", [])
            ):
                errors.append("paper authors must be a list of strings")
            if "year" in entity and entity["year"] is not None and not isinstance(entity["year"], int):
                errors.append("paper year must be an integer or null")
            if "year" not in entity:
                errors.append("paper year field is required and may be null")
            notes_visibility = entity.get("notes_visibility")
            if notes_visibility is not None and notes_visibility not in self.VISIBILITY:
                errors.append(f"invalid notes_visibility {notes_visibility!r}")
        if entity_type == "relation":
            if entity.get("predicate") not in self.PREDICATES:
                errors.append(f"unsupported predicate {entity.get('predicate')!r}")
            if not isinstance(entity.get("source"), str) or not isinstance(entity.get("target"), str):
                errors.append("relation source and target must be string IDs")
        if entity_type == "result" and not (
            entity.get("text") or (entity.get("metric_id") and "value" in entity)
        ):
            errors.append("result requires text or a metric_id/value pair")
        if entity_type == "hypothesis":
            allowed = {"proposed", "active", "testing", "supported", "rejected", "inconclusive", "archived"}
            if entity.get("status", "proposed") not in allowed:
                errors.append(f"invalid hypothesis status {entity.get('status')!r}")
        applies = entity.get("applies_to")
        if applies is not None:
            if not isinstance(applies, dict):
                errors.append("applies_to must be a mapping")
            else:
                for field in ("people", "projects", "related_ideas"):
                    values = applies.get(field, [])
                    if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                        errors.append(f"applies_to.{field} must be a list of string IDs")
        return errors

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Central validation of knowledge schemas, provenance and graph references."""
from __future__ import annotations
from typing import Any
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.schema_registry import SchemaRegistry


class KnowledgeValidator:
    """Validate canonical entities and report actionable, file-oriented errors."""

    VISIBILITY = SchemaRegistry.VISIBILITY
    PREDEFINED_RELATIONS = SchemaRegistry.PREDICATES
    ARRAY_FIELDS = {
        "concept_ids": "concept", "broader": "concept", "narrower": "concept",
        "related_concepts": "concept", "related_papers": "paper", "related_ideas": "idea",
        "related_methods": "method", "claims": "claim", "comments": "comment",
        "ideas": "idea", "hypotheses": "hypothesis", "experiments": None,
        "concepts": "concept", "instances": "instance", "methods": "method",
        "algorithms": "algorithm", "architectures": "architecture", "operators": "operator",
        "formulas": "formula", "datasets": "dataset", "metrics": "metric",
        "results": "result", "evidence": "result", "relations": "relation",
        "papers": "paper", "people": "person", "projects": "project",
        "participants": "person", "members": "person", "related_people": "person",
        "related_projects": "project", "derived_from": None, "inspired_by": None,
        "related_entities": None,
    }
    SINGLE_FIELDS = {
        "paper_id": "paper", "project_id": "project", "author_id": "person",
        "person_id": "person", "metric_id": "metric", "dataset_id": "dataset",
    }

    def __init__(self, store: KnowledgeStore) -> None:
        """Create a validator for a file-backed knowledge store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store
        self.registry = SchemaRegistry()
        self.warnings: list[str] = []

    def validate(self) -> list[str]:
        """Return structural and reference errors; non-blocking duplicate candidates are warnings.
        
        Returns:
            list[str]: Structural and reference errors; non-blocking duplicate candidates are warnings.
        """
        entities = self.store.list()
        errors: list[str] = []
        self.warnings = []
        by_id: dict[str, dict[str, Any]] = {}
        for entity in entities:
            entity_type = str(entity.get("type", ""))
            entity_id = str(entity.get("id", ""))
            path = self.store.entity_path(entity_type, entity_id)
            for message in self.registry.validate_entity(entity):
                errors.append(f"{path}: {entity_type}:{entity_id}: {message}")
            if entity_id in by_id:
                errors.append(
                    f"{path}: Duplicate ID: {entity_id} ({by_id[entity_id].get('type')} and {entity_type})"
                )
            by_id[entity_id] = entity
        known_ids = set(by_id)
        for entity in entities:
            entity_type = str(entity.get("type", ""))
            entity_id = str(entity.get("id", ""))
            path = self.store.entity_path(entity_type, entity_id)
            key = f"{entity_type}:{entity_id}"
            for field, target_id, expected_type in self._references(entity):
                if field == "experiments" and entity_type in {"idea", "hypothesis"}:
                    if Path(target_id).name != target_id or target_id in {"", ".", ".."}:
                        errors.append(f"{path}: {key}: invalid ReMgu run ID {target_id}")
                        continue
                    run_path = self.store.base_path / "runs" / target_id / "run.yaml"
                    if not run_path.is_file():
                        errors.append(f"{path}: {key}: unresolved ReMgu run reference {target_id}")
                    continue
                if field == "run_id" and entity_type == "experiment":
                    if Path(target_id).name != target_id or target_id in {"", ".", ".."}:
                        errors.append(f"{path}: {key}: invalid ReMgu run ID {target_id}")
                        continue
                    run_path = self.store.base_path / "runs" / target_id / "run.yaml"
                    if not run_path.is_file():
                        errors.append(f"{path}: {key}: unresolved ReMgu run reference {target_id}")
                    continue
                target_entity = by_id.get(target_id)
                if target_entity is None:
                    errors.append(f"{path}: {key}: unresolved {field} reference {target_id}")
                elif expected_type and target_entity.get("type") != expected_type:
                    errors.append(
                        f"{path}: {key}: {field} reference {target_id} has type "
                        f"{target_entity.get('type')}, expected {expected_type}"
                    )
            if entity_type == "relation":
                for field in ("source", "target"):
                    target = str(entity.get(field, ""))
                    if target not in known_ids:
                        errors.append(f"{path}: {key}: unresolved relation {field} {target}")
                if entity.get("predicate") not in self.PREDEFINED_RELATIONS:
                    errors.append(f"{path}: {key}: unsupported predicate {entity.get('predicate')!r}")
                else:
                    errors.extend(
                        f"{path}: {key}: {message}"
                        for message in self._relation_compatibility_errors(entity, by_id)
                    )
            if entity_type == "paper":
                notes_visibility = entity.get("notes_visibility")
                if notes_visibility is not None and notes_visibility not in self.VISIBILITY:
                    errors.append(f"{path}: {key}: invalid notes_visibility {notes_visibility!r}")
            aliases = entity.get("aliases", []) or []
            if not isinstance(aliases, list):
                errors.append(f"{path}: {key}: aliases must be a list")
            else:
                normalized = {str(entity.get("name", entity.get("title", ""))).casefold()}
                normalized.update(str(alias).casefold() for alias in aliases)
                for other in entities:
                    if other is entity or other.get("type") != entity_type:
                        continue
                    other_values = {str(other.get("name", other.get("title", ""))).casefold()}
                    other_values.update(str(alias).casefold() for alias in (other.get("aliases", []) or []))
                    overlap = normalized & other_values - {""}
                    if overlap and str(entity.get("id")) < str(other.get("id")):
                        self.warnings.append(
                            f"Possible duplicate {entity_type} entities {entity_id} and {other.get('id')}: {sorted(overlap)}"
                        )
        return errors

    @staticmethod
    def _relation_compatibility_errors(relation: dict[str, Any],
                                       by_id: dict[str, dict[str, Any]]) -> list[str]:
        """Check source/target type compatibility for predicates with a defined domain.
        
        Args:
            relation: relation value used by this operation.
            by_id: by id value used by this operation.
        
        Returns:
            list[str]: The list[str] produced by this operation: check source/target type compatibility for predicates with a defined domain.
        """
        source = by_id.get(str(relation.get("source")))
        target = by_id.get(str(relation.get("target")))
        if source is None or target is None:
            return []
        source_type, target_type = str(source.get("type")), str(target.get("type"))
        predicate = relation.get("predicate")
        allowed: dict[str, tuple[set[str], set[str]]] = {
            "evaluated_on": ({"method", "algorithm", "architecture", "operator"}, {"dataset"}),
            "produces": ({"method", "algorithm", "architecture", "operator", "experiment"}, {"result"}),
            "supports": ({"claim", "result", "hypothesis", "idea"}, {"claim", "result", "hypothesis", "idea"}),
            "contradicts": ({"claim", "result", "hypothesis", "idea"}, {"claim", "result", "hypothesis", "idea"}),
            "extends": ({"method", "algorithm", "architecture", "operator"}, {"method", "algorithm", "architecture", "operator"}),
            "alternative_to": ({"method", "algorithm", "architecture", "operator"}, {"method", "algorithm", "architecture", "operator"}),
        }
        constraint = allowed.get(str(predicate))
        if constraint and (source_type not in constraint[0] or target_type not in constraint[1]):
            return [f"predicate {predicate!r} is incompatible with {source_type} -> {target_type}"]
        return []

    @staticmethod
    def _append_reference(references: list[tuple[str, str, str | None]], field: str,
                          value: Any, expected: str | None) -> None:
        """Append one ID or the first typed ID from a structured reference.
        
        Args:
            references: references value used by this operation.
            field: field value used by this operation.
            value: value value used by this operation.
            expected: expected value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if isinstance(value, dict):
            target = value.get("id")
            if target is None:
                target = next((item for key, item in value.items()
                               if key.endswith("_id") and item is not None), None)
        else:
            target = value
        if target not in (None, ""):
            references.append((field, str(target), expected))

    @classmethod
    def _references(cls, entity: dict[str, Any]) -> list[tuple[str, str, str | None]]:
        """Extract typed references from arrays, nested paper fields and provenance.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            list[tuple[str, str, str | None]]: The list[tuple[str, str, str | None]] produced by this operation: extract typed references from arrays, nested paper fields and provenance.
        """
        references: list[tuple[str, str, str | None]] = []
        entity_type = str(entity.get("type", ""))
        for field, expected in cls.ARRAY_FIELDS.items():
            values = entity.get(field, []) or []
            if isinstance(values, str):
                values = [values]
            if not isinstance(values, list):
                continue
            for value in values:
                # A hypothesis/idea's experiments are ReMgu run IDs, not ontology IDs.
                if field == "experiments" and entity_type in {"idea", "hypothesis"}:
                    cls._append_reference(references, field, value, None)
                else:
                    cls._append_reference(references, field, value, expected)
        for field, expected in cls.SINGLE_FIELDS.items():
            if entity.get(field):
                cls._append_reference(references, field, entity[field], expected)
        if entity_type == "experiment" and entity.get("run_id"):
            cls._append_reference(references, "run_id", entity["run_id"], None)
        applies = entity.get("applies_to", {}) or {}
        if isinstance(applies, dict):
            for value in applies.get("people", []) or []:
                cls._append_reference(references, "applies_to.people", value, "person")
            for value in applies.get("projects", []) or []:
                cls._append_reference(references, "applies_to.projects", value, "project")
            for value in applies.get("related_ideas", []) or []:
                cls._append_reference(references, "applies_to.related_ideas", value, "idea")
        source = entity.get("source")
        if isinstance(source, dict):
            for field, expected in (("paper_id", "paper"), ("person_id", "person"),
                                    ("project_id", "project")):
                if source.get(field):
                    cls._append_reference(references, f"source.{field}", source[field], expected)
        provenance = entity.get("provenance", {}) or {}
        if isinstance(provenance, dict) and provenance.get("source_type") == "paper":
            if provenance.get("source_id"):
                cls._append_reference(references, "provenance.source_id",
                                      provenance["source_id"], "paper")
        return references

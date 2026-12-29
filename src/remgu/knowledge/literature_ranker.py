# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Reproducible local ranking of research materials by shared knowledge."""
from __future__ import annotations

from typing import Any

from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.research_material_manager import ResearchMaterialManager


class LocalLiteratureRanker:
    """Rank local publications by concepts, directed relations, methods and domain."""

    WEIGHTS = {"concepts": 0.40, "relations": 0.30, "methods": 0.20, "domain": 0.10}
    FORMULA_VERSION = "local-literature-v1"

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind ranking to the existing research knowledge workspace.

        Args:
            store: Canonical knowledge store for this workspace.

        Returns:
            None: Initializes access to canonical and Discovery materials.
        """
        self.store = store
        self.materials = ResearchMaterialManager(store.base_path)

    def rank(self, material_id: str, limit: int = 10,
             material_type: str | None = None, year_from: int | None = None,
             year_to: int | None = None) -> list[dict[str, Any]]:
        """Rank other registered materials against one reference publication.

        Args:
            material_id: ID of the reference paper or Discovery material.
            limit: Maximum number of related publications to return.
            material_type: Optional material subtype such as article, preprint or thesis.
            year_from: Optional inclusive earliest publication year.
            year_to: Optional inclusive latest publication year.

        Returns:
            list[dict[str, Any]]: Ranked local materials with component scores and evidence.
        """
        if limit < 1:
            raise ValueError("Literature result limit must be positive")
        if year_from is not None and year_to is not None and year_from > year_to:
            raise ValueError("year_from must not be after year_to")
        reference = self.store.get("paper", material_id) or self.materials.get(material_id)
        if reference is None:
            raise KeyError(f"Research material not found: {material_id}")
        reference_profile = self._profile(reference)
        records = {str(item.get("id")): item for item in self.store.list("paper")}
        for item in self.materials.list("paper"):
            records.setdefault(str(item.get("id")), item)
        ranked = []
        for candidate_id, candidate in records.items():
            if candidate_id == material_id:
                continue
            candidate_type = str(candidate.get("material_type") or candidate.get("publication_type")
                                 or candidate.get("document_type") or "unknown")
            if material_type and candidate_type.casefold() != material_type.casefold():
                continue
            year = candidate.get("year")
            try:
                numeric_year = int(year) if year is not None else None
            except (TypeError, ValueError):
                numeric_year = None
            if year_from is not None and (numeric_year is None or numeric_year < year_from):
                continue
            if year_to is not None and (numeric_year is None or numeric_year > year_to):
                continue
            candidate_profile = self._profile(candidate)
            components = {
                "concepts": self._jaccard(reference_profile["concepts"], candidate_profile["concepts"]),
                "relations": self._jaccard(reference_profile["relations"], candidate_profile["relations"]),
                "methods": self._jaccard(reference_profile["methods"], candidate_profile["methods"]),
                "domain": self._jaccard(reference_profile["domain"], candidate_profile["domain"]),
            }
            available = {key: value for key, value in components.items() if value is not None}
            if available:
                total_weight = sum(self.WEIGHTS[key] for key in available)
                score = sum(self.WEIGHTS[key] * value for key, value in available.items()) / total_weight
            else:
                score = None
            ranked.append({
                "material_id": candidate_id,
                "title": str(candidate.get("title") or candidate_id),
                "authors": candidate.get("authors", []),
                "year": candidate.get("year"),
                "doi": candidate.get("doi"),
                "url": candidate.get("url"),
                "score": round(score, 6) if score is not None else None,
                "components": components,
                "matched": self._matched(reference_profile, candidate_profile),
                "evidence": self._evidence(reference_profile, candidate_profile),
                "material_type": candidate_type,
                "formula_version": self.FORMULA_VERSION,
            })
        ranked.sort(key=lambda item: (item["score"] is None,
                                      -(item["score"] or 0.0), item["title"].casefold(), item["material_id"]))
        return ranked[:limit]

    def _profile(self, material: dict[str, Any]) -> dict[str, set[Any]]:
        """Collect canonical knowledge linked to one publication.

        Args:
            material: Paper or Discovery material record.

        Returns:
            dict[str, set[Any]]: Concept, relation, method and domain feature sets.
        """
        material_id = str(material.get("id", ""))
        profile: dict[str, set[Any]] = {"concepts": set(), "relations": set(),
                                       "methods": set(), "domain": set()}
        for field in ("concept_ids", "concepts", "linked_concepts"):
            profile["concepts"].update(self._normalize_values(material.get(field)))
        for field in ("topic", "domain", "problem_domain", "keywords"):
            profile["domain"].update(self._normalize_values(material.get(field)))
        for entity in self.store.list("concept"):
            if self._linked_to(entity, material_id):
                profile["concepts"].add(str(entity.get("id")))
        for entity_type in ("method", "algorithm"):
            for entity in self.store.list(entity_type):
                if self._linked_to(entity, material_id):
                    profile["methods"].add(str(entity.get("id")))
        for relation in self.store.list("relation"):
            if self._linked_to(relation, material_id):
                source = self._normalize_label(relation.get("source"))
                predicate = self._normalize_label(relation.get("predicate") or relation.get("relation_type"))
                target = self._normalize_label(relation.get("target"))
                if source and predicate and target:
                    profile["relations"].add((source, predicate, target))
        return profile

    def _evidence(self, reference: dict[str, set[Any]],
                  candidate: dict[str, set[Any]]) -> dict[str, list[dict[str, Any]]]:
        """Return canonical source records supporting each shared feature.

        Args:
            reference: Feature sets for the reference publication.
            candidate: Feature sets for the candidate publication.

        Returns:
            dict[str, list[dict[str, Any]]]: Shared concept, relation and method records.
        """
        shared = self._matched(reference, candidate)
        result: dict[str, list[dict[str, Any]]] = {"concepts": [], "relations": [], "methods": []}
        for entity_type, key in (("concept", "concepts"), ("relation", "relations"),
                                 ("method", "methods"), ("algorithm", "methods")):
            for entity in self.store.list(entity_type):
                entity_id = str(entity.get("id", ""))
                if entity_type == "relation":
                    predicate = self._normalize_label(entity.get("predicate") or entity.get("relation_type"))
                    feature = (self._normalize_label(entity.get("source")), predicate,
                               self._normalize_label(entity.get("target")))
                    matched = feature in shared["relations"]
                else:
                    matched = entity_id in shared[key]
                if matched:
                    result[key].append({"id": entity_id, "name": entity.get("name"),
                                        "evidence": entity.get("evidence"),
                                        "provenance": entity.get("provenance")})
        return result

    def _linked_to(self, entity: dict[str, Any], material_id: str) -> bool:
        """Check explicit source and paper links without guessing provenance.

        Args:
            entity: Canonical knowledge record to inspect.
            material_id: Publication ID whose linked records are requested.

        Returns:
            bool: True only when a stored field explicitly references the material.
        """
        provenance = entity.get("provenance") or {}
        values = [entity.get("paper_id"), entity.get("material_id"), entity.get("source_id"),
                  provenance.get("source_id"), provenance.get("material_id")]
        for field in ("paper_ids", "source_ids", "linked_materials"):
            value = entity.get(field)
            if isinstance(value, (list, tuple, set)):
                values.extend(value)
        return material_id in {str(value) for value in values if value is not None}

    def _normalize_values(self, value: Any) -> set[str]:
        """Normalize explicit labels or IDs into a comparable set.

        Args:
            value: Scalar, sequence or mapping of labels and IDs.

        Returns:
            set[str]: Case-folded, trimmed labels with empty values removed.
        """
        if value is None:
            return set()
        if isinstance(value, dict):
            values = list(value.values())
        elif isinstance(value, (list, tuple, set)):
            values = list(value)
        else:
            values = [value]
        return {self._normalize_label(item) for item in values if self._normalize_label(item)}

    def _normalize_label(self, value: Any) -> str:
        """Normalize one ID or domain label for deterministic comparison.

        Args:
            value: Value to convert to a normalized label.

        Returns:
            str: Case-folded, whitespace-normalized label.
        """
        if value is None:
            return ""
        return " ".join(str(value).casefold().split())

    def _jaccard(self, left: set[Any], right: set[Any]) -> float | None:
        """Calculate Jaccard similarity, omitting unavailable empty features.

        Args:
            left: Feature set from the reference material.
            right: Feature set from the candidate material.

        Returns:
            float | None: Jaccard score, or None when either side lacks this feature.
        """
        if not left or not right:
            return None
        union = left | right
        return len(left & right) / len(union) if union else None

    def _matched(self, reference: dict[str, set[Any]],
                 candidate: dict[str, set[Any]]) -> dict[str, list[Any]]:
        """Return exact shared feature labels for the ranking explanation.

        Args:
            reference: Feature sets for the reference publication.
            candidate: Feature sets for the candidate publication.

        Returns:
            dict[str, list[Any]]: Sorted shared concepts, relations, methods and domains.
        """
        return {key: sorted(reference[key] & candidate[key], key=str)
                for key in self.WEIGHTS}

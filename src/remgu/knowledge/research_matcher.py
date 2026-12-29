# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Local, explainable matching between extracted concepts and the ontology."""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from collections import Counter
from typing import Any

import yaml

from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner


class ResearchMatcher:
    """Find possible ontology matches without changing canonical knowledge."""

    _INDEX_CACHE: dict[str, tuple[list[dict[str, Any]], list[list[str]], Counter, int]] = {}
    _MAX_INDEX_CACHE = 8

    def __init__(self, store: KnowledgeStore, config: LLMConfigStore | None = None,
                 runner: LLMRequestRunner | None = None) -> None:
        """Bind matching to canonical knowledge and the existing LLM request queue.

        Args:
            store: Existing file-backed knowledge store.
            config: Optional provider configuration; defaults to the workspace configuration.
            runner: Optional request runner, useful for controlled tests and custom execution.

        Returns:
            None: Initializes local retrieval and optional batch LLM evaluation.
        """
        self.store = store
        self.config = config or LLMConfigStore(store.base_path)
        self.queue = LLMRequestQueue(store.base_path)
        self.runner = runner or LLMRequestRunner(store.base_path, self.config)

    def match_concept(self, concept: dict[str, Any], limit: int = 10) -> list[dict[str, Any]]:
        """Rank canonical concepts that may correspond to one extracted concept.

        Args:
            concept: Extracted concept with a name, definition and optional aliases.
            limit: Maximum number of candidates to return.

        Returns:
            list[dict[str, Any]]: Ranked candidates with scores and explanations.
        """
        if limit < 1:
            raise ValueError("Candidate limit must be positive")
        canonical, document_terms, document_frequency, total_documents = self._retrieval_index()
        source_id = str(concept.get("id", ""))
        query = self._document(concept)
        query_terms = self._terms(query)
        if not query_terms:
            return []
        query_vector = self._vector(query_terms, document_frequency, total_documents)
        graph_ids = self._graph_neighbors(source_id, concept)
        candidates = []
        for item, terms in zip(canonical, document_terms):
            candidate_id = str(item.get("id", ""))
            if not candidate_id or candidate_id == source_id:
                continue
            candidate_vector = self._vector(terms, document_frequency, total_documents)
            lexical = self._cosine(query_vector, candidate_vector)
            graph_match = candidate_id in graph_ids
            score = min(1.0, lexical * 0.85 + (0.15 if graph_match else 0.0))
            if score <= 0 and not graph_match:
                continue
            reasons = []
            if lexical > 0:
                reasons.append(f"lexical TF-IDF similarity: {lexical:.3f}")
            if graph_match:
                reasons.append("connected through an ontology relation")
            candidates.append({
                "candidate_id": candidate_id,
                "name": str(item.get("name") or item.get("title") or candidate_id),
                "score": round(score, 6),
                "components": {"lexical_tfidf": round(lexical, 6), "graph_neighbor": graph_match},
                "retriever": ["tfidf"] + (["ontology_graph"] if graph_match else []),
                "explanation": "; ".join(reasons),
                "decision": "pending",
            })
        candidates.sort(key=lambda item: (-item["score"], item["candidate_id"]))
        return candidates[:limit]

    def match_proposal(self, proposal: dict[str, Any], limit: int = 10) -> dict[str, list[dict[str, Any]]]:
        """Match every extracted concept in a proposal against the ontology.

        Args:
            proposal: Persisted proposal record containing payload entities.
            limit: Maximum candidates per extracted concept.

        Returns:
            dict[str, list[dict[str, Any]]]: Candidate lists keyed by extracted concept ID.
        """
        payload = proposal.get("payload") or {}
        entities = self._proposal_entities(payload)
        relations = [item for item in entities if isinstance(item, dict) and item.get("type") == "relation"]
        matches = {}
        for entity in entities:
            if not isinstance(entity, dict) or entity.get("type") != "concept":
                continue
            concept_id = str(entity.get("id") or entity.get("name") or "unnamed-concept")
            labels = {concept_id, str(entity.get("name") or "")}
            related_records = [relation for relation in relations
                               if str(relation.get("source", "")) in labels
                               or str(relation.get("target", "")) in labels]
            concept_with_relations = dict(entity)
            concept_with_relations["relations"] = related_records
            matches[concept_id] = self.match_concept(concept_with_relations, limit)
        return matches

    def _retrieval_index(self) -> tuple[list[dict[str, Any]], list[list[str]], Counter, int]:
        """Build or reuse a fingerprinted TF-IDF index for canonical concepts.

        Args:
            None: Uses the matcher workspace and its current canonical concept records.

        Returns:
            tuple: Canonical records, token lists, document frequencies and document count.
        """
        canonical = self.store.list("concept")
        documents = [{"id": item.get("id"), "text": self._document(item)} for item in canonical]
        serialized = yaml.safe_dump(documents, allow_unicode=True, sort_keys=True)
        digest = hashlib.sha256((str(self.store.base_path.resolve()) + serialized).encode("utf-8")).hexdigest()
        cached = self._INDEX_CACHE.get(digest)
        if cached is not None:
            return cached
        document_terms = [self._terms(item["text"]) for item in documents]
        document_frequency = Counter()
        for terms in document_terms:
            document_frequency.update(set(terms))
        index = (canonical, document_terms, document_frequency, max(1, len(document_terms)))
        if len(self._INDEX_CACHE) >= self._MAX_INDEX_CACHE:
            self._INDEX_CACHE.pop(next(iter(self._INDEX_CACHE)))
        self._INDEX_CACHE[digest] = index
        return index

    def _proposal_entities(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """Normalize current and legacy proposal concept/relation collections.

        Args:
            payload: Proposal payload in either unified or historical typed-group form.

        Returns:
            list[dict[str, Any]]: Deduplicated entity dictionaries with explicit types.
        """
        result = [dict(item) for item in payload.get("entities", [])
                  if isinstance(item, dict)] if isinstance(payload.get("entities"), list) else []
        typed = {"concepts": "concept", "relations": "relation"}
        for field, entity_type in typed.items():
            values = payload.get(field, [])
            if isinstance(values, dict):
                values = values.get("proposed", []) or values.get("items", [])
            if isinstance(values, list):
                for item in values:
                    if isinstance(item, dict):
                        entity = dict(item)
                        entity.setdefault("type", entity_type)
                        result.append(entity)
        unique = {}
        for item in result:
            if item.get("type") in {"concept", "relation"}:
                key = (str(item.get("type")), str(item.get("id") or item.get("name") or ""))
                unique[key] = item
        return list(unique.values())

    def evaluate_candidates(self, proposal: dict[str, Any],
                            matches: dict[str, list[dict[str, Any]]],
                            provider_name: str | None = None,
                            allow_private_external: bool = False) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
        """Evaluate all candidate pairs in one optional LLM request.

        Args:
            proposal: Source proposal whose privacy status must be respected.
            matches: Local candidate lists keyed by extracted concept ID.
            provider_name: Optional configured provider override.
            allow_private_external: Explicit consent to send private source context externally.

        Returns:
            tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]: Updated candidates and request status metadata.
        """
        config_data = self.config.read_config()
        task_settings = config_data.get("tasks", {}).get("relation_analysis", {})
        if isinstance(task_settings, str):
            routed_provider = task_settings
        elif isinstance(task_settings, dict):
            routed_provider = task_settings.get("provider")
        else:
            routed_provider = None
        selected_provider = provider_name or routed_provider or config_data.get("default_provider")
        if not selected_provider:
            raise ValueError("No LLM provider is configured; run 'research llm configure' first")
        settings = self.config.get_provider(str(selected_provider))
        from remgu.knowledge.extraction_service import ExtractionService
        source = proposal.get("source") or {}
        private = bool(source.get("private", source.get("visibility", "private") == "private"))
        ExtractionService._check_privacy(
            {"visibility": "private" if private else "shared"},
            ExtractionService._is_local_provider(settings), allow_private_external,
        )
        concept_entities = {
            str(item.get("id")): item
            for item in self._proposal_entities(proposal.get("payload") or {})
            if isinstance(item, dict) and item.get("type") == "concept"
        }
        batch = []
        for concept_id, candidates in matches.items():
            concept = concept_entities.get(concept_id, {})
            batch.append({
                "concept_id": concept_id,
                "concept_name": concept.get("name") or concept.get("text") or concept_id,
                "candidates": [{"candidate_id": item.get("candidate_id"),
                                "candidate_name": item.get("name")} for item in candidates],
            })
        prompt = (
            "Evaluate ontology candidate pairs in one batch. Do not edit or merge the ontology. "
            "For each pair choose one relation type: equivalent, same_as, broader, narrower, part_of, has_part, "
            "related_alternative, related, or unrelated. Be conservative; lexical similarity alone "
            "does not prove equivalence. Return only JSON: {\"decisions\":[{\"concept_id\":\"...\", "
            "\"candidate_id\":\"...\", \"relation_type\":\"related\", "
            "\"explanation\":\"...\"}]}\n\n"
            + yaml.safe_dump(batch, allow_unicode=True, sort_keys=False)
        )
        generation = settings.get("generation", {}) or {}
        cache_key = hashlib.sha256(
            f"{selected_provider}:{settings['model']}:{prompt}".encode("utf-8")
        ).hexdigest()
        cache = proposal.setdefault("match_llm_cache", {})
        cached = cache.get(cache_key)
        if isinstance(cached, list):
            self._apply_decisions(matches, cached)
            return matches, {"status": "cached", "provider": str(selected_provider),
                             "model": str(settings["model"]), "cache_key": cache_key}
        request_id = self.queue.enqueue(
            str(selected_provider), str(settings["model"]), "relation_analysis",
            {"prompt": prompt, "temperature": 0.0,
             "max_tokens": generation.get("max_tokens", 3000),
             "structured": True, "private": private},
        )
        try:
            from remgu.knowledge.extraction_service import ExtractionService
            response = self.runner.run_one(request_id)
            data = ExtractionService.parse_response(response)
            decisions = data.get("decisions", [])
            if not isinstance(decisions, list):
                raise ValueError("LLM match response field 'decisions' must be an array")
            cache[cache_key] = decisions
            self._apply_decisions(matches, decisions)
            return matches, {"status": "completed", "request_id": request_id,
                             "provider": str(selected_provider), "model": str(settings["model"]),
                             "cache_key": cache_key}
        except Exception as exc:
            return matches, {"status": "failed", "request_id": request_id,
                             "provider": str(selected_provider), "model": str(settings["model"]),
                             "error": str(exc)[:500]}


    def record_decision(self, proposal_id: str, concept_id: str, candidate_id: str,
                        decision: str, relation_type: str | None = None,
                        explanation: str = "") -> dict[str, Any]:
        """Persist a researcher's explicit decision for one ontology candidate.

        Args:
            proposal_id: ID of the extraction proposal containing the candidate.
            concept_id: ID of the extracted concept being reviewed.
            candidate_id: ID of the canonical ontology candidate.
            decision: One of accept, reject or defer.
            relation_type: Relation to create when accepting; defaults to related.
            explanation: Researcher's rationale stored with the decision.

        Returns:
            dict[str, Any]: Updated candidate decision record.
        """
        allowed_decisions = {"accept", "reject", "defer"}
        allowed_relations = {"equivalent", "same_as", "broader", "narrower", "is_a",
                            "part_of", "has_part", "related_alternative", "related"}
        if decision not in allowed_decisions:
            raise ValueError(f"Unsupported candidate decision: {decision}")
        proposal = self.store.get("proposal", proposal_id)
        if proposal is None:
            raise KeyError(f"Proposal not found: {proposal_id}")
        candidates = proposal.get("match_candidates", {}).get(concept_id, [])
        selected = next((item for item in candidates
                         if str(item.get("candidate_id")) == candidate_id), None)
        if selected is None:
            raise KeyError(f"Candidate {candidate_id} not found for concept {concept_id}")
        if self.store.get("concept", candidate_id) is None:
            raise KeyError(f"Canonical concept not found: {candidate_id}")
        from datetime import datetime, timezone
        selected["decision"] = decision
        selected["decision_explanation"] = explanation
        selected["decided_at"] = datetime.now(timezone.utc).isoformat()
        if decision == "accept":
            selected_relation = relation_type or selected.get("llm_relation_type") or "related"
            if selected_relation not in allowed_relations:
                raise ValueError(f"Unsupported relation type: {selected_relation}")
            selected["accepted_relation_type"] = selected_relation
        proposal["match_status"] = "reviewed" if all(
            item.get("decision") in allowed_decisions
            for group in proposal.get("match_candidates", {}).values() for item in group
        ) else "pending_review"
        self.store.save(proposal, overwrite=True)
        return dict(selected)

    def create_accepted_relation(self, proposal_id: str, concept_id: str,
                                 candidate_id: str) -> str:
        """Create a canonical relation only after an explicit accepted decision.

        Args:
            proposal_id: Proposal containing the reviewed match.
            concept_id: Extracted concept identifier used as the relation source.
            candidate_id: Canonical concept identifier used as the relation target.

        Returns:
            str: ID of the newly persisted canonical relation.
        """
        proposal = self.store.get("proposal", proposal_id)
        if proposal is None:
            raise KeyError(f"Proposal not found: {proposal_id}")
        candidates = proposal.get("match_candidates", {}).get(concept_id, [])
        selected = next((item for item in candidates
                         if str(item.get("candidate_id")) == candidate_id), None)
        if selected is None or selected.get("decision") != "accept":
            raise ValueError("A candidate must be explicitly accepted before creating a relation")
        payload = proposal.get("payload") or {}
        extracted = next((item for item in payload.get("entities", [])
                          if isinstance(item, dict) and str(item.get("id")) == concept_id), None)
        if extracted is None:
            raise KeyError(f"Extracted concept not found: {concept_id}")
        if self.store.get("concept", concept_id) is None:
            raise ValueError(
                f"Extracted concept {concept_id} must be accepted into the ontology before a relation is created"
            )
        relation_type = selected.get("accepted_relation_type", "related")
        relation_id = self.store.safe_id(f"match-{proposal_id}-{concept_id}-{candidate_id}")
        existing = self.store.get("relation", relation_id)
        if existing is not None:
            return relation_id
        self.store.save({"id": relation_id, "type": "relation",
                         "source": concept_id, "predicate": relation_type,
                         "target": candidate_id, "proposal_id": proposal_id,
                         "provenance": {"source": "researcher_review",
                                        "proposal_id": proposal_id,
                                        "review_status": "accepted"}})
        return relation_id

    def _apply_decisions(self, matches: dict[str, list[dict[str, Any]]],
                         decisions: list[dict[str, Any]]) -> None:
        """Apply valid LLM relation labels to retrieved candidates.

        Args:
            matches: Candidate lists keyed by extracted concept ID.
            decisions: Structured LLM decisions returned or loaded from cache.

        Returns:
            None: Adds relation labels and explanations to matching candidates.
        """
        decision_map = {(str(item.get("concept_id")), str(item.get("candidate_id"))): item
                        for item in decisions if isinstance(item, dict)}
        allowed = {"equivalent", "same_as", "broader", "narrower", "part_of", "has_part",
                   "related_alternative", "related", "unrelated"}
        for concept_id, candidates in matches.items():
            for candidate in candidates:
                decision = decision_map.get((concept_id, str(candidate.get("candidate_id"))))
                if decision and decision.get("relation_type") in allowed:
                    candidate["llm_relation_type"] = decision["relation_type"]
                    candidate["llm_explanation"] = str(decision.get("explanation") or "")

    def _document(self, entity: dict[str, Any]) -> str:
        """Build the text used by local candidate retrieval.

        Args:
            entity: Concept record whose searchable fields are combined.

        Returns:
            str: Normalized source text for matching.
        """
        values = [entity.get("name"), entity.get("definition"), entity.get("description"),
                  entity.get("text"), entity.get("keywords"), entity.get("aliases")]
        return " ".join(self._flatten(value) for value in values if value is not None)

    def _flatten(self, value: Any) -> str:
        """Convert nested aliases and keyword values into searchable text.

        Args:
            value: String, sequence or scalar value to convert.

        Returns:
            str: Space-separated textual representation.
        """
        if isinstance(value, (list, tuple, set)):
            return " ".join(self._flatten(item) for item in value)
        if isinstance(value, dict):
            return " ".join(self._flatten(item) for item in value.values())
        return str(value)

    def _terms(self, value: str) -> list[str]:
        """Return normalized words and character n-grams for TF-IDF retrieval.

        Args:
            value: Text to tokenize.

        Returns:
            list[str]: Unique word and character n-gram features.
        """
        normalized = unicodedata.normalize("NFKC", value).casefold()
        words = re.findall(r"[\w]+", normalized, flags=re.UNICODE)
        features = list(words)
        for word in words:
            if len(word) >= 3:
                padded = f"^{word}$"
                features.extend(padded[index:index + size]
                                for size in (2, 3, 4)
                                for index in range(max(0, len(padded) - size + 1)))
        return features

    def _vector(self, terms: list[str], document_frequency: Counter,
                total_documents: int) -> dict[str, float]:
        """Build a smoothed TF-IDF vector for one concept description.

        Args:
            terms: Word and character n-gram features for the concept.
            document_frequency: Number of canonical concepts containing each feature.
            total_documents: Number of canonical concepts in the index.

        Returns:
            dict[str, float]: Sparse TF-IDF feature vector.
        """
        counts = Counter(terms)
        vector = {}
        for term, count in counts.items():
            inverse_frequency = math.log((1 + total_documents) / (1 + document_frequency.get(term, 0))) + 1
            vector[term] = (count / max(1, len(terms))) * inverse_frequency
        return vector

    def _cosine(self, left: dict[str, float], right: dict[str, float]) -> float:
        """Calculate cosine similarity between sparse TF-IDF vectors.

        Args:
            left: First sparse vector.
            right: Second sparse vector.

        Returns:
            float: Cosine similarity in the inclusive range from zero to one.
        """
        common = set(left).intersection(right)
        numerator = sum(left[key] * right[key] for key in common)
        left_norm = math.sqrt(sum(value * value for value in left.values()))
        right_norm = math.sqrt(sum(value * value for value in right.values()))
        if not left_norm or not right_norm:
            return 0.0
        return numerator / (left_norm * right_norm)

    def _graph_neighbors(self, source_id: str, concept: dict[str, Any]) -> set[str]:
        """Collect one-hop canonical concepts connected to known concept references.

        Args:
            source_id: Extracted concept identifier, if one is available.
            concept: Extracted concept and its relation context.

        Returns:
            set[str]: Canonical concept IDs adjacent to referenced concepts.
        """
        seeds = {source_id} if self.store.get("concept", source_id) else set()
        relations = concept.get("relations", [])
        if isinstance(relations, list):
            for relation in relations:
                if isinstance(relation, dict):
                    for field in ("source", "target"):
                        value = relation.get(field)
                        if isinstance(value, str) and self.store.get("concept", value):
                            seeds.add(value)
        canonical_ids = {str(item.get("id")) for item in self.store.list("concept")}
        neighbors = set()
        for relation in self.store.list("relation"):
            source = str(relation.get("source", ""))
            target = str(relation.get("target", ""))
            if source in seeds and target in canonical_ids:
                neighbors.add(target)
            if target in seeds and source in canonical_ids:
                neighbors.add(source)
        return neighbors - seeds

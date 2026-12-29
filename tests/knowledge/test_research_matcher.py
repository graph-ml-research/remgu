"""Tests for local ontology candidate retrieval."""

import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path

from remgu import KnowledgeStore, ResearchMatcher, LLMConfigStore


class TestResearchMatcher(unittest.TestCase):
    """Verify explainable retrieval without canonical ontology mutation."""

    def test_exact_and_alias_similarity_returns_ranked_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "long-memory", "type": "concept", "name": "Long-term memory",
                        "definition": "Persistent neural memory across sequences", "aliases": ["LTM"]})
            matcher = ResearchMatcher(store)
            results = matcher.match_concept({"id": "candidate-1", "type": "concept",
                                             "name": "Long term memory", "definition": "Persistent neural memory"})
            self.assertEqual(results[0]["candidate_id"], "long-memory")
            self.assertGreater(results[0]["score"], 0.5)
            self.assertIn("tfidf", results[0]["retriever"])

    def test_graph_neighbor_is_added_even_when_lexical_similarity_is_low(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "memory", "type": "concept", "name": "Memory"})
            store.save({"id": "surprise", "type": "concept", "name": "Surprise metric"})
            store.save({"id": "relation-1", "type": "relation", "source": "memory",
                        "predicate": "related", "target": "surprise"})
            matcher = ResearchMatcher(store)
            results = matcher.match_concept({"id": "memory", "type": "concept",
                                             "name": "Memory", "relations": []})
            self.assertEqual(results[0]["candidate_id"], "surprise")
            self.assertIn("ontology_graph", results[0]["retriever"])

    def test_proposal_matching_only_processes_concept_entities(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "graph-learning", "type": "concept", "name": "Graph learning"})
            proposal = {"payload": {"entities": [
                {"id": "new-graph", "type": "concept", "name": "Graph learning"},
                {"id": "claim-1", "type": "claim", "text": "A claim"},
            ]}}
            matches = ResearchMatcher(store).match_proposal(proposal)
            self.assertEqual(list(matches), ["new-graph"])
            self.assertEqual(matches["new-graph"][0]["candidate_id"], "graph-learning")

    def test_legacy_typed_concept_groups_are_matched(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "canonical", "type": "concept", "name": "Neural memory"})
            proposal = {"payload": {"concepts": [{"id": "legacy-concept",
                                                   "name": "Neural memory"}]}}
            matches = ResearchMatcher(store).match_proposal(proposal)
            self.assertIn("legacy-concept", matches)
            self.assertEqual(matches["legacy-concept"][0]["candidate_id"], "canonical")

    def test_tfidf_index_is_cached_and_invalidated_after_concept_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "Graph memory"})
            store.save({"id": "concept-b", "type": "concept", "name": "Neural retrieval"})
            matcher = ResearchMatcher(store)
            with unittest.mock.patch.object(matcher, "_terms", wraps=matcher._terms) as tokenize:
                matcher.match_concept({"id": "new-a", "name": "Graph memory"})
                first_count = tokenize.call_count
                matcher.match_concept({"id": "new-b", "name": "Neural retrieval"})
                self.assertEqual(tokenize.call_count - first_count, 1)
                store.save({"id": "concept-c", "type": "concept", "name": "Graph retrieval"})
                before = tokenize.call_count
                matcher.match_concept({"id": "new-c", "name": "Graph retrieval"})
                self.assertEqual(tokenize.call_count - before, 4)

    def test_empty_query_and_invalid_limit_are_handled(self):
        with tempfile.TemporaryDirectory() as directory:
            matcher = ResearchMatcher(KnowledgeStore(directory))
            self.assertEqual(matcher.match_concept({"name": ""}), [])
            with self.assertRaises(ValueError):
                matcher.match_concept({"name": "concept"}, 0)

    def test_llm_evaluates_all_pairs_in_one_request(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            runner = Mock()
            runner.run_one.return_value = (
                '{"decisions":[{"concept_id":"new-concept","candidate_id":"canonical",'
                '"relation_type":"equivalent","explanation":"Same definition."}]}'
            )
            matcher = ResearchMatcher(store, config, runner)
            proposal = {"source": {"private": True}, "payload": {"entities": [
                {"id": "new-concept", "type": "concept", "name": "New concept"},
            ]}}
            matches = {"new-concept": [{"candidate_id": "canonical", "name": "Canonical", "score": 0.8}]}
            updated, status = matcher.evaluate_candidates(proposal, matches)
            runner.run_one.assert_called_once()
            self.assertEqual(status["status"], "completed")
            self.assertEqual(updated["new-concept"][0]["llm_relation_type"], "equivalent")
            cached, cached_status = matcher.evaluate_candidates(proposal, matches)
            self.assertEqual(cached_status["status"], "cached")
            self.assertEqual(cached["new-concept"][0]["llm_relation_type"], "equivalent")
            runner.run_one.assert_called_once()

    def test_private_material_is_not_sent_to_external_match_provider_without_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("external", "https://api.example.invalid/v1", "m", "key", "openai_compatible")
            runner = Mock()
            matcher = ResearchMatcher(store, config, runner)
            with self.assertRaises(PermissionError):
                matcher.evaluate_candidates({"source": {"private": True}}, {}, "external")
            runner.run_one.assert_not_called()


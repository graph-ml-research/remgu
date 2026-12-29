"""Tests for explicit ontology candidate review decisions."""
import tempfile
import unittest

from remgu import KnowledgeStore, ResearchMatcher


class TestResearchMatchDecisions(unittest.TestCase):
    """Verify review persistence and explicit relation creation."""

    def test_decision_is_saved_without_mutating_ontology(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "canonical", "type": "concept", "name": "Canonical"})
            store.save({"id": "proposal-1", "type": "proposal", "payload": {"entities": [
                {"id": "new-concept", "type": "concept", "name": "New concept"}]},
                "match_candidates": {"new-concept": [{"candidate_id": "canonical", "score": 0.8}]}})
            result = ResearchMatcher(store).record_decision(
                "proposal-1", "new-concept", "canonical", "accept", "related", "Reviewed by researcher")
            self.assertEqual(result["decision"], "accept")
            self.assertIsNone(store.get("relation", "match-proposal-1-new-concept-canonical"))

    def test_relation_requires_acceptance_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "canonical", "type": "concept", "name": "Canonical"})
            store.save({"id": "proposal-1", "type": "proposal", "payload": {"entities": [
                {"id": "new-concept", "type": "concept", "name": "New concept"}]},
                "match_candidates": {"new-concept": [{"candidate_id": "canonical", "score": 0.8}]}})
            matcher = ResearchMatcher(store)
            with self.assertRaises(ValueError):
                matcher.create_accepted_relation("proposal-1", "new-concept", "canonical")
            matcher.record_decision("proposal-1", "new-concept", "canonical", "accept")
            store.save({"id": "new-concept", "type": "concept", "name": "New concept"})
            first = matcher.create_accepted_relation("proposal-1", "new-concept", "canonical")
            second = matcher.create_accepted_relation("proposal-1", "new-concept", "canonical")
            self.assertEqual(first, second)
            self.assertIsNotNone(store.get("relation", first))

    def test_relation_creation_requires_extracted_concept_to_be_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "canonical", "type": "concept", "name": "Canonical"})
            store.save({"id": "proposal-1", "type": "proposal", "payload": {"entities": [
                {"id": "new-concept", "type": "concept", "name": "New concept"}]},
                "match_candidates": {"new-concept": [{"candidate_id": "canonical"}]}})
            matcher = ResearchMatcher(store)
            matcher.record_decision("proposal-1", "new-concept", "canonical", "accept")
            with self.assertRaisesRegex(ValueError, "must be accepted"):
                matcher.create_accepted_relation("proposal-1", "new-concept", "canonical")

    def test_rejects_unknown_relation_type(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "canonical", "type": "concept", "name": "Canonical"})
            store.save({"id": "proposal-1", "type": "proposal", "payload": {},
                        "match_candidates": {"new": [{"candidate_id": "canonical"}]}})
            with self.assertRaises(ValueError):
                ResearchMatcher(store).record_decision(
                    "proposal-1", "new", "canonical", "accept", "made_up")

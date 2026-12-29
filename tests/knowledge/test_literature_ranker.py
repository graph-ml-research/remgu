"""Tests for deterministic local literature ranking."""

import tempfile
import unittest

from remgu import KnowledgeStore, LocalLiteratureRanker


class TestLocalLiteratureRanker(unittest.TestCase):
    """Verify Jaccard components and renormalized feature weights."""

    def test_rank_uses_weighted_jaccard_components(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Reference", "topic": ["graphs"]})
            store.save({"id": "paper-b", "type": "paper", "title": "Related", "topic": ["graphs"]})
            for entity in (
                {"id": "concept-a", "type": "concept", "paper_id": "paper-a"},
                {"id": "concept-shared", "type": "concept", "paper_ids": ["paper-a", "paper-b"]},
                {"id": "concept-b", "type": "concept", "paper_id": "paper-b"},
                {"id": "method-shared", "type": "method", "paper_ids": ["paper-a", "paper-b"]},
                {"id": "relation-shared", "type": "relation", "paper_ids": ["paper-a", "paper-b"],
                 "source": "concept-shared", "predicate": "related", "target": "method-shared"},
            ):
                store.save(entity)
            result = LocalLiteratureRanker(store).rank("paper-a")
            self.assertEqual(result[0]["material_id"], "paper-b")
            self.assertAlmostEqual(result[0]["components"]["concepts"], 1 / 3)
            self.assertEqual(result[0]["components"]["relations"], 1.0)
            self.assertEqual(result[0]["components"]["methods"], 1.0)
            self.assertEqual(result[0]["components"]["domain"], 1.0)
            self.assertAlmostEqual(result[0]["score"], 0.733333, places=5)

    def test_missing_components_are_excluded_and_weights_renormalized(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Reference"})
            store.save({"id": "paper-b", "type": "paper", "title": "Candidate"})
            store.save({"id": "concept-a", "type": "concept", "paper_id": "paper-a"})
            result = LocalLiteratureRanker(store).rank("paper-a")
            self.assertIsNone(result[0]["score"])
            self.assertIsNone(result[0]["components"]["concepts"])



    def test_material_type_and_year_filters_are_applied(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Reference", "year": 2022})
            store.save({"id": "paper-b", "type": "paper", "title": "Preprint", "year": 2021,
                        "material_type": "preprint", "topic": ["graphs"]})
            store.save({"id": "paper-c", "type": "paper", "title": "Thesis", "year": 2024,
                        "material_type": "thesis", "topic": ["graphs"]})
            ranker = LocalLiteratureRanker(store)
            result = ranker.rank("paper-a", material_type="thesis", year_from=2023)
            self.assertEqual([item["material_id"] for item in result], ["paper-c"])
            self.assertIn("concepts", result[0]["evidence"])
            with self.assertRaises(ValueError):
                ranker.rank("paper-a", year_from=2025, year_to=2020)

    def test_unknown_reference_and_invalid_limit_raise_clear_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            ranker = LocalLiteratureRanker(KnowledgeStore(directory))
            with self.assertRaises(KeyError):
                ranker.rank("missing")
            with self.assertRaises(ValueError):
                ranker.rank("missing", 0)

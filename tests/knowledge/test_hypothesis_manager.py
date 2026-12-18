# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for hypothesis lifecycle and run links."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.idea_manager import IdeaManager
from remgu.knowledge.hypothesis_manager import HypothesisManager


class TestHypothesisManager(unittest.TestCase):
    """Ensure run links are references and terminal states require interpretation."""

    def test_lifecycle_and_run_link(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            idea_id = IdeaManager(store).create("An idea")
            manager = HypothesisManager(store)
            hypothesis_id = manager.create_from_idea(idea_id, "A testable hypothesis")
            with self.assertRaises(ValueError):
                manager.set_status(hypothesis_id, "supported")
            manager.set_status(hypothesis_id, "testing")
            run_dir = Path(directory) / "runs" / "run-001"
            run_dir.mkdir(parents=True)
            (run_dir / "run.yaml").write_text("run_id: run-001\n", encoding="utf-8")
            manager.link_run(hypothesis_id, "run-001", "baseline")
            manager.set_status(hypothesis_id, "supported", "Criterion met")
            entity = store.get("hypothesis", hypothesis_id)
            self.assertEqual(entity["experiments"], ["run-001"])
            self.assertEqual(entity["status"], "supported")
            self.assertNotIn("metrics", entity)

    def test_missing_run_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            idea_id = IdeaManager(store).create("An idea")
            hypothesis_id = HypothesisManager(store).create_from_idea(idea_id, "Test")
            with self.assertRaises(FileNotFoundError):
                HypothesisManager(store).link_run(hypothesis_id, "missing")

    def test_hypothesis_can_link_to_result_without_copying_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            idea_id = IdeaManager(store).create("An idea")
            hypothesis_id = HypothesisManager(store).create_from_idea(idea_id, "Test")
            store.save({"id": "result-a", "type": "result", "text": "A measured outcome"})
            HypothesisManager(store).link_result(hypothesis_id, "result-a")
            hypothesis = store.get("hypothesis", hypothesis_id)
            self.assertEqual(hypothesis["results"], ["result-a"])
            self.assertNotIn("metrics", hypothesis)

    def test_supports_full_review_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            idea_id = IdeaManager(store).create("A research idea")
            manager = HypothesisManager(store)
            hypothesis_id = manager.create_from_idea(idea_id, "A testable hypothesis")
            for status in ("under_review", "accepted", "planned", "testing"):
                manager.set_status(hypothesis_id, status)
                self.assertEqual(store.get("hypothesis", hypothesis_id)["status"], status)

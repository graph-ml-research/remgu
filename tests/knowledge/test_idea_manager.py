# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for manual research idea management."""
import tempfile
import unittest
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.idea_manager import IdeaManager


class TestIdeaManager(unittest.TestCase):
    """Check private-by-default ideas and applicability filtering."""

    def test_create_and_filter_idea(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = IdeaManager(KnowledgeStore(directory))
            idea_id = manager.create("Test idea", people=["person-a"], projects=["project-a"])
            self.assertEqual(idea_id, "idea-001")
            self.assertEqual(manager.list(person="person-a")[0]["text"], "Test idea")
            self.assertEqual(manager.list(person="person-b"), [])
            self.assertEqual(manager.list(project="project-a")[0]["visibility"], "private")

    def test_reject_empty_idea(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                IdeaManager(KnowledgeStore(directory)).create(" ")

    def test_idea_can_link_to_papers_concepts_methods_hypotheses_and_runs(self):
        from pathlib import Path
        from remgu.knowledge.knowledge_validator import KnowledgeValidator
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Paper",
                        "authors": [], "year": None})
            store.save({"id": "concept-a", "type": "concept", "name": "Concept"})
            store.save({"id": "method-a", "type": "method", "name": "Method"})
            store.save({"id": "hypothesis-a", "type": "hypothesis", "text": "Hypothesis"})
            run_dir = Path(directory) / "runs" / "run-001"
            run_dir.mkdir(parents=True)
            (run_dir / "run.yaml").write_text("run_id: run-001", encoding="utf-8")
            manager = IdeaManager(store)
            idea_id = manager.create(
                "Linked idea", related_papers=["paper-a"], related_concepts=["concept-a"],
                related_methods=["method-a"], hypotheses=["hypothesis-a"], experiments=["run-001"]
            )
            idea = store.get("idea", idea_id)
            self.assertEqual(idea["related_papers"], ["paper-a"])
            self.assertEqual(manager.list(related_to="run-001")[0]["id"], idea_id)
            self.assertEqual(KnowledgeValidator(store).validate(), [])

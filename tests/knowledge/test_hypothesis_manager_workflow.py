"""Tests for research note lifecycle, links and history."""
import tempfile
import unittest

from remgu import HypothesisManager, KnowledgeStore


class TestHypothesisManagerWorkflow(unittest.TestCase):
    """Verify research notes can be created, edited and linked."""

    def test_create_update_and_link_records(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Paper A"})
            store.save({"id": "concept-a", "type": "concept", "name": "Concept A"})
            manager = HypothesisManager(store)
            note_id = manager.create("Test whether concept A improves the result",
                                     linked_materials=["paper-a"])
            manager.update_text(note_id, "Test whether concept A improves validation results", "student")
            manager.link_entity(note_id, "concept", "concept-a")
            note = store.get("hypothesis", note_id)
            self.assertEqual(note["status"], "idea")
            self.assertIn("paper-a", note["linked_materials"])
            self.assertIn("concept-a", note["linked_concepts"])
            self.assertEqual(len(note["history"]), 2)

    def test_status_changes_are_recorded_in_history(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = HypothesisManager(store)
            note_id = manager.create("Test a research assumption")
            manager.set_status(note_id, "under_investigation")
            manager.set_status(note_id, "supported", "Observed support in validation")
            note = store.get("hypothesis", note_id)
            self.assertEqual(note["status"], "supported")
            self.assertEqual([item["field"] for item in note["history"]], ["status", "status"])
            self.assertEqual(note["interpretations"][-1]["text"], "Observed support in validation")

    def test_create_rejects_empty_text_and_unknown_type(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = HypothesisManager(KnowledgeStore(directory))
            with self.assertRaises(ValueError):
                manager.create(" ")
            with self.assertRaises(ValueError):
                manager.create("Text", hypothesis_type="unsupported")

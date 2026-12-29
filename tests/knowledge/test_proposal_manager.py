# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for human-reviewed proposals."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge import KnowledgeStore, ProposalManager


class TestProposalManager(unittest.TestCase):
    """Ensure proposals do not mutate canonical records before acceptance."""

    def test_review_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"id": "concept-a", "type": "concept", "name": "A"}})
            self.assertIsNone(store.get("concept", "concept-a"))
            manager.review(proposal_id, "accept")
            self.assertEqual(store.get("concept", "concept-a")["name"], "A")

    def test_existing_entity_requires_explicit_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "Original"})
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"id": "concept-a", "type": "concept", "name": "Proposed"}})
            with self.assertRaises(FileExistsError):
                manager.review(proposal_id, "accept")
            manager.review(proposal_id, "accept", replace_existing=True)
            self.assertEqual(store.get("concept", "concept-a")["name"], "Proposed")

    def test_edit_proposal(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"id": "concept-a", "type": "concept", "name": "A"}})
            manager.edit(proposal_id, {"id": "concept-a", "type": "concept", "name": "Edited"})
            self.assertEqual(store.get("proposal", proposal_id)["status"], "modified")

    def test_partial_accept_and_reject_records_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "method-a", "type": "method", "name": "Method"})
            store.save({"id": "dataset-a", "type": "dataset", "name": "Dataset"})
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"entities": [
                {"id": "concept-new", "type": "concept", "name": "New concept"},
                {"id": "relation-new", "type": "relation", "source": "method-a",
                 "target": "dataset-a", "predicate": "evaluated_on"},
            ]}})
            manager.review(proposal_id, "accept", selected_items=["concept-new"], reviewer="person-a")
            self.assertIsNotNone(store.get("concept", "concept-new"))
            self.assertIsNone(store.get("relation", "relation-new"))
            manager.review(proposal_id, "reject", selected_items=["relation-new"], reviewer="person-a")
            self.assertEqual(store.get("proposal", proposal_id)["status"], "partially_accepted")
            history = list((Path(directory) / "knowledge" / "history").glob("*.yaml"))
            self.assertEqual(len(history), 2)

    def test_legacy_proposal_without_new_sections_remains_reviewable(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {
                "concepts": [{"id": "legacy-concept", "name": "Legacy concept"}],
                "interpretations": [{"text": "Model interpretation", "provenance": "model_interpretation"}],
            }})
            accepted = manager.review(proposal_id, "accept", selected_items=["legacy-concept"])
            self.assertEqual(accepted, ["concept:legacy-concept"])
            saved = store.get("proposal", proposal_id)
            self.assertEqual(saved["payload"]["interpretations"][0]["text"], "Model interpretation")
            self.assertNotIn("summary", saved["payload"])
            self.assertNotIn("experiments", saved["payload"])

    def test_schema_extension_is_reviewed_but_not_applied_automatically(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"schema_extensions": [
                {"name": "new_entity_type", "description": "A proposed type"}
            ]}})
            accepted = manager.review(proposal_id, "accept", selected_items=["schema-extension-001"])
            self.assertEqual(accepted, ["schema_extension:schema-extension-001"])
            self.assertFalse((Path(directory) / "knowledge" / "new_entity_type").exists())

    def test_note_revision_requires_explicit_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Paper",
                        "authors": [], "year": None})
            paper_path = store.entity_path("paper", "paper-a").with_name("paper.md")
            paper_path.write_text("old notes", encoding="utf-8")
            revision_path = Path(directory) / "imported_exchanges" / "bundle" / "notes" / "paper-a.md"
            revision_path.parent.mkdir(parents=True)
            revision_path.write_text("new notes", encoding="utf-8")
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"paper_notes_revisions": [{
                "id": "revision-a", "paper_id": "paper-a",
                "content_file": str(revision_path.relative_to(directory)),
            }]}})
            with self.assertRaises(FileExistsError):
                manager.review(proposal_id, "accept", selected_items=["revision-a"])
            self.assertEqual(paper_path.read_text(encoding="utf-8"), "old notes")
            manager.review(proposal_id, "accept", selected_items=["revision-a"], replace_existing=True)
            self.assertEqual(paper_path.read_text(encoding="utf-8"), "new notes")
            backups = list((Path(directory) / "knowledge" / "history" / "note-backups").glob("*.md"))
            self.assertEqual(len(backups), 1)

    def test_batch_is_validated_before_any_entity_is_written(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            manager = ProposalManager(store)
            proposal_id = manager.create({"payload": {"entities": [
                {"id": "concept-valid", "type": "concept", "name": "Valid"},
                {"id": "relation-invalid", "type": "relation", "source": "missing",
                 "target": "missing-too", "predicate": "unsupported"},
            ]}})
            with self.assertRaises(ValueError):
                manager.review(proposal_id, "accept")
            self.assertIsNone(store.get("concept", "concept-valid"))

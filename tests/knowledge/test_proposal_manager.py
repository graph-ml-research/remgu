# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for human-reviewed proposals."""
import tempfile
import unittest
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

"""Tests for rollback of partially written proposal reviews."""
import tempfile
import unittest
from unittest.mock import patch

from remgu import KnowledgeStore
from remgu.knowledge.proposal_manager import ProposalManager


class TestProposalTransaction(unittest.TestCase):
    """Verify failed proposal acceptance restores every canonical file."""

    def test_failure_after_entity_and_proposal_writes_restores_tree(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "proposal-1", "type": "proposal", "status": "proposed",
                        "payload": {"entities": [
                            {"id": "concept-new", "type": "concept", "name": "New concept"}
                        ]}})
            proposal_path = store.entity_path("proposal", "proposal-1")
            original_proposal = proposal_path.read_bytes()
            manager = ProposalManager(store)
            with patch.object(manager, "_write_history", side_effect=OSError("simulated disk failure")):
                with self.assertRaisesRegex(OSError, "simulated disk failure"):
                    manager.review("proposal-1", "accept")
            self.assertIsNone(store.get("concept", "concept-new"))
            self.assertEqual(proposal_path.read_bytes(), original_proposal)
            history = store.root / "history"
            self.assertFalse(history.exists())

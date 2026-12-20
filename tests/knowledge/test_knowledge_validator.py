# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for knowledge validation."""
import tempfile
import unittest
from remgu.knowledge import KnowledgeStore, KnowledgeValidator


class TestKnowledgeValidator(unittest.TestCase):
    """Check visibility and reference integrity validation."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = KnowledgeStore(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_valid_graph(self):
        self.store.save({"id": "concept-a", "type": "concept", "name": "A"})
        self.store.save({"id": "idea-a", "type": "idea", "text": "Idea", "visibility": "shared"})
        self.assertEqual(KnowledgeValidator(self.store).validate(), [])

    def test_invalid_visibility(self):
        self.store.save({"id": "idea-a", "type": "idea", "text": "Idea", "visibility": "team"})
        self.assertTrue(any("invalid visibility" in error for error in KnowledgeValidator(self.store).validate()))

    def test_duplicate_ids_across_types(self):
        self.store.save({"id": "same-id", "type": "concept", "name": "A"})
        self.store.save({"id": "same-id", "type": "idea", "text": "B"})
        self.assertTrue(any("Duplicate ID" in error for error in KnowledgeValidator(self.store).validate()))

    def test_unresolved_reference(self):
        self.store.save({"id": "idea-a", "type": "idea", "text": "Idea", "related_ideas": ["missing"]})
        self.assertTrue(any("unresolved" in error for error in KnowledgeValidator(self.store).validate()))

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for deterministic knowledge retrieval."""
import tempfile
import unittest
from remgu.knowledge import KnowledgeStore, KnowledgeSearch


class TestKnowledgeSearch(unittest.TestCase):
    """Check lexical ranking and typed context grouping."""

    def test_search_and_context(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "graph-traversal", "type": "concept", "name": "Graph Traversal"})
            store.save({"id": "idea-1", "type": "idea", "text": "Graph traversal for Mamba"})
            search = KnowledgeSearch(store)
            self.assertEqual(search.search("graph traversal")[0]["id"], "graph-traversal")
            self.assertIn("idea", search.context("Mamba"))

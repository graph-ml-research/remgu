# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for privacy-aware knowledge retrieval modes."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_search import KnowledgeSearch


class TestKnowledgeSearchPrivacy(unittest.TestCase):
    """Ensure callers can exclude private records from an external-LLM context."""

    def test_private_entities_are_excluded_only_when_requested(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "idea-private", "type": "idea",
                        "text": "Graph Mamba secret", "visibility": "private"})
            search = KnowledgeSearch(store)
            self.assertEqual(search.search("Graph Mamba", include_private=False), [])
            self.assertEqual(search.search("Graph Mamba", include_private=True)[0]["id"], "idea-private")

    def test_private_paper_notes_are_not_used_for_external_search(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "Graph Mamba",
                        "authors": [], "year": None, "notes_visibility": "private"})
            notes = store.entity_path("paper", "paper-a").with_name("paper.md")
            notes.write_text("classified private note", encoding="utf-8")
            search = KnowledgeSearch(store)
            self.assertEqual(search.search("classified", include_private=False), [])
            self.assertEqual(search.search("classified", include_private=True)[0]["id"], "paper-a")

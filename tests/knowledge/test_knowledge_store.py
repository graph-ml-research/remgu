# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for the canonical knowledge store."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge import KnowledgeStore


class TestKnowledgeStore(unittest.TestCase):
    """Verify persistence and non-destructive writes."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = KnowledgeStore(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_round_trip(self):
        self.store.save({"id": "idea-1", "type": "idea", "text": "Test", "visibility": "private"})
        self.assertEqual(self.store.get("idea", "idea-1")["text"], "Test")

    def test_refuses_overwrite(self):
        self.store.save({"id": "x", "type": "concept", "name": "A"})
        with self.assertRaises(FileExistsError):
            self.store.save({"id": "x", "type": "concept", "name": "B"})

    def test_paper_markdown_created(self):
        path = self.store.save({"id": "paper-x", "type": "paper", "title": "Paper"})
        self.assertTrue(path.with_name("paper.md").is_file())

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for paper CSV ingestion."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge import KnowledgeStore, PaperCsvImporter


class TestPaperCsvImporter(unittest.TestCase):
    """Verify CSV imports are stable and repeatable."""

    def test_idempotent_import(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "papers.csv"
            source.write_text("title,authors,year,url,extra\nPaper A,A;B,2024,https://example.org/a,x\n", encoding="utf-8")
            store = KnowledgeStore(Path(directory) / ".research")
            importer = PaperCsvImporter(store)
            self.assertEqual(importer.import_file(source), {"created": 1, "skipped": 0})
            self.assertEqual(importer.import_file(source), {"created": 0, "skipped": 1})
            paper = store.list("paper")[0]
            self.assertEqual(paper["extra"], {"extra": "x"})

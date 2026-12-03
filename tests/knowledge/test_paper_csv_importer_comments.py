# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for private comments imported from paper CSV files."""
import csv
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.paper_csv_importer import PaperCsvImporter
from remgu.knowledge.knowledge_validator import KnowledgeValidator


class TestPaperCsvImporterComments(unittest.TestCase):
    """Keep spreadsheet comments as private Comment entities, not public paper metadata."""

    def test_csv_comments_become_private_comment_entities(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory) / "research")
            csv_path = Path(directory) / "papers.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["Title", "Authors", "Year", "Comments"])
                writer.writeheader()
                writer.writerow({"Title": "Graph paper", "Authors": "A;B",
                                 "Year": "2025", "Comments": "Researcher-only note"})
            importer = PaperCsvImporter(store)
            result = importer.import_file(csv_path, {
                "title": "Title", "authors": "Authors", "year": "Year", "comments": "Comments"
            })
            self.assertEqual(result["created"], 1)
            paper = store.list("paper")[0]
            self.assertEqual(len(paper["comments"]), 1)
            comment = store.get("comment", paper["comments"][0])
            self.assertEqual(comment["visibility"], "private")
            self.assertEqual(comment["text"], "Researcher-only note")
            self.assertEqual(KnowledgeValidator(store).validate(), [])

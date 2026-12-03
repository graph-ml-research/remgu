# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for optional paper PDF attachments."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.paper_attachment_manager import PaperAttachmentManager


class TestPaperAttachmentManager(unittest.TestCase):
    """Ensure PDF files are attached without changing canonical paper metadata unexpectedly."""

    def test_attach_pdf_without_optional_parser(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory) / "research")
            store.save({"id": "paper-a", "type": "paper", "title": "A", "authors": [], "year": None})
            source = Path(directory) / "source.pdf"
            source.write_bytes(b"%PDF-1.4\n% test")
            result = PaperAttachmentManager(store).attach_pdf("paper-a", source)
            self.assertTrue(result["path"].endswith("attachments/source.pdf"))
            self.assertTrue((Path(directory) / "research" / result["path"]).is_file())

    def test_reject_invalid_pdf_header(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "A", "authors": [], "year": None})
            source = Path(directory) / "not.pdf"
            source.write_text("not a PDF", encoding="utf-8")
            with self.assertRaises(ValueError):
                PaperAttachmentManager(store).attach_pdf("paper-a", source)

    def test_optional_text_extraction_writes_page_labels(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch

        class FakePage:
            """Fake PDF page exposing deterministic extracted text."""

            def extract_text(self):
                return "page body"

        class FakeReader:
            """Fake pypdf reader."""

            def __init__(self, path):
                self.pages = [FakePage(), FakePage()]

        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory) / "research")
            store.save({"id": "paper-a", "type": "paper", "title": "A", "authors": [], "year": None})
            source = Path(directory) / "source.pdf"
            source.write_bytes(b"%PDF-1.4\n% test")
            fake_pypdf = SimpleNamespace(PdfReader=FakeReader)
            with patch("importlib.util.find_spec", return_value=object()), patch.dict(sys.modules, {"pypdf": fake_pypdf}):
                result = PaperAttachmentManager(store).attach_pdf("paper-a", source, extract_text=True)
            text_path = Path(directory) / "research" / result["text_path"]
            content = text_path.read_text(encoding="utf-8")
            self.assertIn("## Page 1", content)
            self.assertIn("## Page 2", content)
            self.assertTrue(result["text_extracted"])

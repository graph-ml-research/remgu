import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.paper_attachment_manager import PaperAttachmentManager


class FakePage:
            """Fake PDF page exposing deterministic extracted text."""

            def extract_text(self):
                return "page body"

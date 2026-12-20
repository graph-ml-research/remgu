from .fake_pdf_page import FakePage

import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.paper_attachment_manager import PaperAttachmentManager


class FakeReader:
            """Fake pypdf reader."""

            def __init__(self, path):
                self.pages = [FakePage(), FakePage()]

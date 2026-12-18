import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml

from remgu import DraftReplyService, ResearchMaterialManager


class TestDraftReplyService(unittest.TestCase):
    from .fake_draft_config import FakeConfig

    from .fake_draft_runner import FakeRunner

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.materials = ResearchMaterialManager(self.temp.name)

    def test_draft_is_saved_and_never_sent(self):
        discussion = self.materials.register("discussion", "Seminar discussion", text="Participant A asks whether method X generalizes.")
        paper = self.materials.register("paper", "Study of method X", text="The authors report a limited result.", visibility="shared")
        service = DraftReplyService(self.temp.name, config=self.FakeConfig(), runner=self.FakeRunner())
        result = service.create(discussion["id"], paper_ids=[paper["id"]], language="English")
        self.assertTrue(Path(result["markdown_path"]).read_text(encoding="utf-8").startswith("A carefully qualified"))
        metadata = yaml.safe_load(Path(result["metadata_path"]).read_text(encoding="utf-8"))
        self.assertEqual(metadata["discussion_id"], discussion["id"])
        self.assertEqual(metadata["paper_ids"], [paper["id"]])
        self.assertFalse(metadata["sent"])
        self.assertEqual(metadata["status"], "draft")

    def test_private_external_material_requires_explicit_consent(self):
        discussion = self.materials.register("discussion", "Private discussion", text="Confidential details.")
        service = DraftReplyService(self.temp.name, config=self.FakeConfig("openai_compatible"), runner=object())
        with self.assertRaises(PermissionError):
            service.create(discussion["id"])

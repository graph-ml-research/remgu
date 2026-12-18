import tempfile
import unittest
from pathlib import Path

from remgu import ResearchMaterialManager


class TestResearchMaterialManager(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager = ResearchMaterialManager(self.temp.name)

    def test_material_and_multiple_representations(self):
        paper = self.manager.register("paper", "A paper", doi="10.1234/ABC", year=2024)
        again = self.manager.register("paper", "Different title", doi="10.1234/abc")
        self.assertEqual(paper["id"], again["id"])
        local = Path(self.temp.name) / "paper.pdf"
        local.write_bytes(b"pdf")
        updated = self.manager.add_representation(paper["id"], str(local), "pdf")
        self.assertEqual(len(updated["representations"]), 1)
        self.assertTrue(updated["representations"][0]["sha256"])

    def test_nonpaper_materials_are_supported(self):
        note = self.manager.register("note", "Research note", text="Some idea")
        self.assertEqual(self.manager.get(note["id"])["type"], "note")

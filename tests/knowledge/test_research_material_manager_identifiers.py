import tempfile
import unittest

from remgu import ResearchMaterialManager


class TestResearchMaterialManagerIdentifiers(unittest.TestCase):
    def test_arxiv_identifier_matches_existing_paper_and_adds_representation(self):
        with tempfile.TemporaryDirectory() as directory:
            manager = ResearchMaterialManager(directory)
            first = manager.register("paper", "Original title", source_ids={"arxiv": "2501.00663"})
            second = manager.register("paper", "Updated title", source_ids={"arxiv": "2501.00663"},
                                      url="https://arxiv.org/pdf/2501.00663.pdf", representation_type="pdf")
            self.assertEqual(first["id"], second["id"])
            self.assertEqual(len(second["representations"]), 1)
            self.assertEqual(second["representations"][0]["type"], "pdf")
            self.assertEqual(second["representations"][0]["url"], "https://arxiv.org/pdf/2501.00663.pdf")

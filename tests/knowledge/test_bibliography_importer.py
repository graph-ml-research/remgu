import unittest

from remgu import BibliographyImporter


class TestBibliographyImporter(unittest.TestCase):
    def test_ris_and_bibtex_import(self):
        ris = "TY  - JOUR\nTI  - A study\nAU  - Doe, Jane\nPY  - 2022\nDO  - 10.1/test\nER  -\n"
        parsed = BibliographyImporter.parse_ris(ris)
        self.assertEqual(parsed[0]["title"], "A study")
        self.assertEqual(parsed[0]["year"], 2022)
        bib = "@article{key, title={Nested {Title}}, author={Jane Doe and John Roe}, year={2021}}"
        parsed = BibliographyImporter.parse_bibtex(bib)
        self.assertEqual(parsed[0]["title"], "Nested {Title}")
        self.assertEqual(len(parsed[0]["authors"]), 2)

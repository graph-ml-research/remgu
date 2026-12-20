import tempfile
import unittest
from pathlib import Path
from remgu import BibliographyImporter


class TestBibliographyImporterCsv(unittest.TestCase):
    def test_imports_researchrabbit_style_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'export.csv'
            path.write_text('Title,Authors,Year,DOI,URL\nPaper One,"A Author; B Author",2024,10.1234/abc,https://example.org',encoding='utf-8')
            records=BibliographyImporter.parse(path)
            self.assertEqual(records[0]['title'],'Paper One')
            self.assertEqual(records[0]['year'],2024)

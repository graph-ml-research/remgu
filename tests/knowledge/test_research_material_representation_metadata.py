import tempfile
import unittest
from pathlib import Path
from remgu import ResearchMaterialManager


class TestResearchMaterialRepresentationMetadata(unittest.TestCase):
    def test_representation_records_availability_license_checksum_and_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'paper.pdf'; file.write_bytes(b'pdf')
            manager=ResearchMaterialManager(Path(tmp)/'workspace')
            item=manager.register('paper','A paper')
            item=manager.add_representation(item['id'],str(file),'pdf',license_name='CC-BY-4.0')
            representation=item['representations'][0]
            self.assertTrue(representation['available'])
            self.assertEqual(representation['license'],'CC-BY-4.0')
            self.assertTrue(representation['sha256'])
            self.assertEqual(representation['extraction_status'],'not_started')

import tempfile
import unittest
from pathlib import Path
import yaml
from remgu import SearchSessionManager


class TestSearchSessionManager(unittest.TestCase):
    def test_persists_candidate_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'discovery'/'sessions'; root.mkdir(parents=True)
            (root/'s.yaml').write_text(yaml.safe_dump({'results':[{'doi':'10/x'}]}))
            decision=SearchSessionManager(tmp).decide('s','10/x','save')
            self.assertEqual(decision['action'],'save')

    def test_register_executes_registration(self):
        from remgu import ResearchMaterialManager
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'discovery' / 'sessions'; root.mkdir(parents=True)
            (root / 's.yaml').write_text(yaml.safe_dump({'results': [
                {'doi': '10.1234/example', 'title': 'Example paper', 'authors': ['A'], 'year': 2024}
            ]}), encoding='utf-8')
            outcome = SearchSessionManager(tmp).decide('s', '10.1234/example', 'register')
            self.assertEqual(ResearchMaterialManager(tmp).get(outcome['material_id'])['title'], 'Example paper')

    def test_link_requires_existing_target_and_creates_typed_link(self):
        from remgu import ResearchMaterialManager
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'discovery' / 'sessions'; root.mkdir(parents=True)
            (root / 's.yaml').write_text(yaml.safe_dump({'results': [
                {'doi': '10.1234/example', 'title': 'Example paper', 'year': 2024}
            ]}), encoding='utf-8')
            manager = ResearchMaterialManager(tmp)
            target = manager.register('note', 'Reading notes', material_id='reading-notes')
            outcome = SearchSessionManager(tmp).decide('s', '10.1234/example', 'link',
                                                        target_material_id=target['id'])
            source = manager.get(outcome['material_id'])
            self.assertEqual(source['links'][0]['target_id'], target['id'])

    def test_open_invokes_supplied_opener(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'discovery' / 'sessions'; root.mkdir(parents=True)
            (root / 's.yaml').write_text(yaml.safe_dump({'results': [{'id': 'candidate',
                'title': 'Example', 'url': 'https://example.org/paper'}]}), encoding='utf-8')
            opened = []
            result = SearchSessionManager(tmp).decide('s', 'candidate', 'open', opener=opened.append)
            self.assertEqual(opened, ['https://example.org/paper'])
            self.assertEqual(result['opened_url'], opened[0])

    def test_open_rejects_non_http_candidate_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'discovery' / 'sessions'; root.mkdir(parents=True)
            (root / 's.yaml').write_text(yaml.safe_dump({'results': [{'id': 'candidate',
                'title': 'Local file', 'url': 'file:///etc/passwd'}]}), encoding='utf-8')
            with self.assertRaises(ValueError):
                SearchSessionManager(tmp).decide('s', 'candidate', 'open', opener=lambda url: None)

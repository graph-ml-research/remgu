import tempfile
import unittest
from pathlib import Path
from remgu import WorkspaceCompatibilityChecker


class TestWorkspaceCompatibilityChecker(unittest.TestCase):
    def test_inspects_legacy_workspace_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/'runs').mkdir()
            result=WorkspaceCompatibilityChecker().inspect(tmp)
            self.assertTrue(result['valid'])
            self.assertTrue((Path(tmp)/'runs').is_dir())

    def test_reports_semantic_schema_errors(self):
        from remgu import KnowledgeStore
        with tempfile.TemporaryDirectory() as tmp:
            store = KnowledgeStore(tmp)
            store.save({'id': 'hyp-a', 'type': 'hypothesis', 'text': 'A hypothesis', 'status': 'not-a-status'})
            result = WorkspaceCompatibilityChecker().inspect(tmp)
            self.assertFalse(result['valid'])
            self.assertTrue(any('invalid hypothesis status' in error for error in result['semantic_errors']))

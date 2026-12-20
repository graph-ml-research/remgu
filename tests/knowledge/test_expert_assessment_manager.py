import tempfile
import unittest
from remgu import ExpertAssessmentManager


class TestExpertAssessmentManager(unittest.TestCase):
    def test_create_and_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = ExpertAssessmentManager(tmp)
            item = manager.create('paper-1', 'reviewer', 4, 'Strong evidence', evidence=[{'source_id':'paper-1','quote':'sample'}])
            reviewed = manager.update_status(item['id'], 'verified', 'chair')
            self.assertEqual(reviewed['status'], 'verified')
            self.assertEqual(reviewed['evidence'][0]['source_id'], 'paper-1')

    def test_rejects_bad_rating(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): ExpertAssessmentManager(tmp).create('p','a',6,'r')

    def test_evidence_coordinates_and_audit_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = ExpertAssessmentManager(tmp)
            item = manager.create('paper-2', 'reviewer', 5, 'Precise support',
                evidence=[{'source_id': 'paper-2', 'quote': 'exact text', 'pdf_page': 3,
                           'char_start': 120, 'char_end': 130}])
            manager.update_status(item['id'], 'verified', 'chair', reviewer_signature='sig:chair')
            events = manager.history(item['id'])
            self.assertEqual([event['action'] for event in events], ['created', 'status_changed'])
            self.assertEqual(events[1]['reviewer_signature'], 'sig:chair')
            self.assertEqual(events[1]['previous_hash'], events[0]['event_hash'])

    def test_rejects_invalid_evidence_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                ExpertAssessmentManager(tmp).create('p', 'a', 3, 'r',
                    evidence=[{'source_id': 'p', 'quote': 'x', 'char_start': 10, 'char_end': 4}])

    def test_detects_audit_log_tampering(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            manager = ExpertAssessmentManager(tmp)
            item = manager.create('paper-3', 'reviewer', 3, 'Reason')
            audit_path = Path(tmp) / 'discovery' / 'assessments' / f"{item['id']}.jsonl"
            audit_path.write_text(audit_path.read_text(encoding='utf-8').replace('reviewer', 'attacker'),
                                  encoding='utf-8')
            with self.assertRaises(ValueError):
                manager.history(item['id'])

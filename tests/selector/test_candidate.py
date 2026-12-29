"""Tests for the deterministic selector candidate value object."""

import unittest

from remgu.example.candidate import Candidate


class TestCandidate(unittest.TestCase):
    """Verify candidate ranking metadata is preserved."""

    def test_candidate_keeps_score_order_and_record(self):
        """Retain the score, stable insertion order and selected record."""
        record = {"example_id": "item-1"}
        candidate = Candidate(0.75, 2, record)
        self.assertEqual(candidate.score, 0.75)
        self.assertEqual(candidate.order, 2)
        self.assertEqual(candidate.record, record)

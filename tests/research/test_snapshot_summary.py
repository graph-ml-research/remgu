"""Tests for aggregate research snapshot counts."""

import unittest

from remgu.research_snapshot_summary import ResearchSnapshotSummary


class TestResearchSnapshotSummary(unittest.TestCase):
    """Verify snapshot counters default to zero and can be populated."""

    def test_summary_counters_are_independent(self):
        """Store execution and review counts without implicit recalculation."""
        summary = ResearchSnapshotSummary(total_runs=4, completed=2, failed=1, needs_review=3)
        self.assertEqual(summary.total_runs, 4)
        self.assertEqual(summary.completed, 2)
        self.assertEqual(summary.failed, 1)
        self.assertEqual(summary.needs_review, 3)

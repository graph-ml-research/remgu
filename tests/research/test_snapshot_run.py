"""Tests for one derived research snapshot run."""

import unittest
from datetime import datetime, timezone

from remgu.research_snapshot_run import ResearchSnapshotRun


class TestResearchSnapshotRun(unittest.TestCase):
    """Verify snapshot run fields retain their source values."""

    def test_run_snapshot_keeps_lifecycle_and_research_data(self):
        """Preserve identifiers, hypothesis, timestamps and metric records."""
        started = datetime.now(timezone.utc)
        snapshot = ResearchSnapshotRun(
            "run-001", "H1", {"type": "new"}, "completed", "reviewed",
            started, None, "Supported", "Repeat with another seed",
            metrics=[{"name": "accuracy", "value": 0.9}],
        )
        self.assertEqual(snapshot.run_id, "run-001")
        self.assertEqual(snapshot.hypothesis, "H1")
        self.assertEqual(snapshot.started_at, started)
        self.assertEqual(snapshot.metrics[0]["value"], 0.9)

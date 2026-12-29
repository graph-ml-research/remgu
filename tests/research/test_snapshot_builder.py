"""Tests for building an in-memory research snapshot."""

import tempfile
import unittest

from remgu import ResearchSnapshotBuilder


class TestResearchSnapshotBuilder(unittest.TestCase):
    """Verify snapshot construction is read-only and supports empty workspaces."""

    def test_build_returns_empty_snapshot_for_new_workspace(self):
        """Build a zero-run snapshot without creating run records."""
        with tempfile.TemporaryDirectory() as directory:
            snapshot = ResearchSnapshotBuilder(directory, describe_examples=False).build()
            self.assertEqual(snapshot.summary.total_runs, 0)
            self.assertEqual(snapshot.runs, [])

    def test_descriptions_require_a_provider_when_enabled(self):
        """Reject an enabled description feature without its project adapter."""
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "requires an example_provider"):
                ResearchSnapshotBuilder(directory)

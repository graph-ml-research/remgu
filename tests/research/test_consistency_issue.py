"""Tests for one consistency finding."""

import unittest

from remgu import ConsistencyIssue


class TestConsistencyIssue(unittest.TestCase):
    """Verify a finding retains its stable code and severity."""

    def test_issue_defaults_to_warning(self):
        """Store the run, code and human explanation with warning severity."""
        issue = ConsistencyIssue("run-001", "missing_metric", "Metric missing")
        self.assertEqual(issue.run_id, "run-001")
        self.assertEqual(issue.code, "missing_metric")
        self.assertEqual(issue.severity, "warning")

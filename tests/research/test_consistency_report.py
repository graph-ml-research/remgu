"""Tests for the consistency report value object."""

import unittest

from remgu import ConsistencyIssue, ConsistencyReport


class TestConsistencyReport(unittest.TestCase):
    """Verify report status is derived from its issue collection."""

    def test_report_is_ok_only_when_no_issues_exist(self):
        """An empty report is clean and a report with a finding is not."""
        self.assertTrue(ConsistencyReport().ok)
        issue = ConsistencyIssue("run-001", "missing_metric", "Metric is missing")
        self.assertFalse(ConsistencyReport(issues=[issue]).ok)

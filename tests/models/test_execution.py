"""Tests for the execution lifecycle model."""

import unittest
from datetime import datetime, timezone

from remgu.models.execution import Execution


class TestExecution(unittest.TestCase):
    """Verify execution state and timestamps are retained."""

    def test_execution_keeps_lifecycle_fields(self):
        """Store status, timestamps and failure details without transformation."""
        started = datetime.now(timezone.utc)
        error = {"type": "RuntimeError", "message": "failed"}
        execution = Execution("failed", started, None, error)
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.started_at, started)
        self.assertEqual(execution.error, error)

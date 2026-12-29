"""Tests for the dashboard tracking decorator."""

import unittest
from unittest.mock import MagicMock

from remgu.dashboard.dashboard_tracked_callable import DashboardTrackedCallable


class TestDashboardTrackedCallable(unittest.TestCase):
    """Verify decorated functions execute inside the dashboard run context."""

    def test_wrapped_function_runs_inside_dashboard_context(self):
        """Return the wrapped function result and pass sampling settings to the server."""
        server = MagicMock()
        tracked = DashboardTrackedCallable(server, lambda value: value * 2, interval=0.25)
        self.assertEqual(tracked(4), 8)
        server.run.assert_called_once_with(metrics=None, interval=0.25)

    def test_initial_decorator_object_accepts_one_callable(self):
        """Support the two-stage decorator form without nested functions."""
        server = MagicMock()
        decorator = DashboardTrackedCallable(server, interval=0.5)
        wrapped = decorator(lambda: "finished")
        self.assertEqual(wrapped(), "finished")
        with self.assertRaisesRegex(TypeError, "exactly one callable"):
            decorator()

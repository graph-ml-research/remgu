"""Tests for research motivation metadata."""

import unittest

from remgu.models.motivation import Motivation


class TestMotivation(unittest.TestCase):
    """Verify motivation type and optional reference."""

    def test_reference_defaults_to_none(self):
        """A new research direction does not require a reference."""
        self.assertIsNone(Motivation("new").reference)

    def test_reference_is_preserved(self):
        """Keep the identifier that motivated a follow-up run."""
        self.assertEqual(Motivation("previous_run", "run-001").reference, "run-001")

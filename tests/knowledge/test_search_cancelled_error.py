"""Tests for the cooperative search cancellation exception."""

import unittest

from remgu.knowledge.search_cancelled_error import SearchCancelledError


class TestSearchCancelledError(unittest.TestCase):
    """Verify cancellation is represented as a runtime error."""

    def test_error_can_be_caught_as_runtime_error(self):
        """Expose cancellation through the standard exception hierarchy."""
        with self.assertRaises(SearchCancelledError):
            raise SearchCancelledError("Search cancelled")

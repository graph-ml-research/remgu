"""Tests for the human research review model."""

import unittest

from remgu.models.review import Review


class TestReview(unittest.TestCase):
    """Verify review state defaults and interpretation fields."""

    def test_review_starts_waiting_for_human_review(self):
        """A new run is not scientifically reviewed by execution alone."""
        review = Review()
        self.assertEqual(review.status, "needs_review")
        self.assertIsNone(review.conclusion)
        self.assertIsNone(review.next_step)

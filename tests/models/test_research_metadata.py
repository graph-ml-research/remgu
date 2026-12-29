"""Tests for research metadata."""

import unittest

from remgu.models.motivation import Motivation
from remgu.models.research_metadata import ResearchMetadata


class TestResearchMetadata(unittest.TestCase):
    """Verify hypothesis and motivation remain associated."""

    def test_metadata_keeps_hypothesis_and_motivation(self):
        """Preserve the research hypothesis and its motivation object."""
        motivation = Motivation("previous_run", "run-001")
        metadata = ResearchMetadata("H2", motivation)
        self.assertEqual(metadata.hypothesis, "H2")
        self.assertIs(metadata.motivation, motivation)

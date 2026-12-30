# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for source-grounded paper synthesis validation."""
import unittest

from remgu.knowledge.paper_synthesis_service import PaperSynthesisService


class TestPaperSynthesisService(unittest.TestCase):
    """Verify synthesis output normalization and evidence-safe defaults."""

    def test_validate_normalizes_sections_and_ranks(self):
        """Keep supported sections and bound model-provided importance scores."""
        result = PaperSynthesisService._validate({
            "key_contribution": "A contribution",
            "ranked_ideas": [{"title": "Core idea", "importance": 9}],
            "concept_map": [{"name": "Memory", "importance": 0, "relations": []}],
            "methods": ["Gradient descent"],
        })
        self.assertEqual(result["ranked_ideas"][0]["importance"], 5)
        self.assertEqual(result["concept_map"][0]["importance"], 1)
        self.assertEqual(result["methods"], ["Gradient descent"])
        self.assertEqual(result["contradictions"], [])

    def test_validate_rejects_non_array_sections(self):
        """Reject malformed structured sections instead of silently displaying them."""
        with self.assertRaises(ValueError):
            PaperSynthesisService._validate({"results": "not an array"})

    def test_prompt_requires_epistemic_separation(self):
        """Require the prompt to distinguish author claims from model interpretation."""
        prompt = PaperSynthesisService._prompt({"paper": {"title": "Example"}})
        self.assertIn("Separate what the authors explicitly report from your interpretation", prompt)
        self.assertIn("contradictions", prompt)
        self.assertIn("cross_paper_connections", prompt)


if __name__ == "__main__":
    unittest.main()

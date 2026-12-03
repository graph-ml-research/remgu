# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for the provider interface default structured-output behavior."""
import unittest
from remgu.knowledge.llm_provider import LLMProvider


class FakeProvider(LLMProvider):
    """Minimal provider used to test the interface contract."""

    def generate(self, prompt, temperature=0.0, max_tokens=4000):
        """Return the input prompt."""
        return prompt


class TestLLMProvider(unittest.TestCase):
    """Ensure providers without JSON mode still satisfy structured calls."""

    def test_default_structured_generation_uses_generate(self):
        self.assertEqual(FakeProvider().generate_structured("json"), "json")

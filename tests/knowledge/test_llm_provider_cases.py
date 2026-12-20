"""Tests for the provider interface default structured-output behavior."""

import unittest

from remgu.knowledge.llm_provider import LLMProvider

from .fake_llm_provider import FakeProvider


class TestLLMProvider(unittest.TestCase):
    """Ensure providers without JSON mode still satisfy structured calls."""

    def test_default_structured_generation_uses_generate(self):
        self.assertEqual(FakeProvider().generate_structured("json"), "json")

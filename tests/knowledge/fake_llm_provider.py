"""Tests for the provider interface default structured-output behavior."""

import unittest

from remgu.knowledge.llm_provider import LLMProvider


class FakeProvider(LLMProvider):
    """Minimal provider used to test the interface contract."""

    def generate(self, prompt, temperature=0.0, max_tokens=4000):
        """Return the input prompt."""
        return prompt

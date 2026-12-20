"""Tests for durable request execution, recovery and explicit fallback."""

import tempfile

import unittest

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.llm_request_queue import LLMRequestQueue

from remgu.knowledge.llm_request_runner import LLMRequestRunner


class FakeProvider:
    """Provider fake returning configured output or raising an error."""

    def __init__(self, response):
        self.response = response

    def generate(self, prompt, temperature=0.0, max_tokens=4000):
        """Return output or raise the configured failure."""
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def generate_structured(self, prompt, temperature=0.0, max_tokens=4000):
        """Return structured output through the same deterministic fake."""
        return self.generate(prompt, temperature, max_tokens)

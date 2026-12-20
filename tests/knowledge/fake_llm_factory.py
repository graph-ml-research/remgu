"""Tests for durable request execution, recovery and explicit fallback."""

import tempfile

import unittest

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.llm_request_queue import LLMRequestQueue

from remgu.knowledge.llm_request_runner import LLMRequestRunner

from .fake_llm_request_provider import FakeProvider


class FakeFactory:
    """Provider factory fake recording provider selections."""

    def __init__(self, outputs):
        self.outputs = outputs
        self.created = []

    def create(self, settings):
        """Create a fake provider for a configured provider name."""
        name = settings["name"]
        self.created.append(name)
        return FakeProvider(self.outputs[name])

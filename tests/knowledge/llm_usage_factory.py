from .llm_usage_provider import UsageProvider

import tempfile
import unittest
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from .fake_llm_request_provider import FakeProvider
from .fake_llm_factory import FakeFactory


class UsageFactory:
            """Factory returning a provider with deterministic token usage."""

            def create(self, settings):
                return UsageProvider()

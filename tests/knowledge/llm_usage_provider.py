import tempfile
import unittest
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from .fake_llm_request_provider import FakeProvider
from .fake_llm_factory import FakeFactory


class UsageProvider(FakeProvider):
            """Fake provider exposing token counts."""

            def __init__(self):
                super().__init__("ok")
                self.last_usage = {"prompt_tokens": 1000, "completion_tokens": 1000}

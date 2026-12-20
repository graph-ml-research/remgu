import json
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.extraction_service import ExtractionService
from .fake_extraction_runner import FakeRunner


class InvalidProvider:
            """Return malformed JSON to exercise extraction failure handling."""

            def generate_structured(self, prompt, temperature=0.0, max_tokens=4000):
                return "{not-json"

            def generate(self, prompt, temperature=0.0, max_tokens=4000):
                return "{not-json"

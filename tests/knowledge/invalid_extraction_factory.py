from .invalid_extraction_provider import InvalidProvider

import json
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.extraction_service import ExtractionService
from .fake_extraction_runner import FakeRunner


class InvalidFactory:
            """Return the deterministic invalid provider."""

            def create(self, settings):
                return InvalidProvider()

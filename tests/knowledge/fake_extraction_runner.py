"""Tests for structured extraction into proposals without canonical mutation."""

import json

import tempfile

import unittest

from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.extraction_service import ExtractionService


class FakeRunner:
    """Return a deterministic JSON response instead of calling an external provider."""

    def __init__(self, response):
        self.response = response
        self.request_ids = []

    def run_one(self, request_id):
        """Return the fixture response for the queued request."""
        self.request_ids.append(request_id)
        return self.response

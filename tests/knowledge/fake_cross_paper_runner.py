"""Tests for cross-paper comparison proposals."""

import json

import tempfile

import unittest

from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.extraction_service import ExtractionService

from remgu.knowledge.cross_paper_analyzer import CrossPaperAnalyzer


class FakeRunner:
    """Return deterministic analysis JSON."""

    def run_one(self, request_id):
        """Return an empty but valid structured analysis."""
        return json.dumps({"concepts": [], "methods": [], "relations": [],
                           "ideas": [], "claims": [], "schema_extensions": [],
                           "summary": "No shared method found"})

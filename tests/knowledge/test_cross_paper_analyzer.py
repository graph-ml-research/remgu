# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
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


class TestCrossPaperAnalyzer(unittest.TestCase):
    """Ensure cross-paper analysis requires multiple papers and creates a proposal."""

    def test_analyze_two_papers(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            for paper_id in ("paper-a", "paper-b"):
                store.save({"id": paper_id, "type": "paper", "title": paper_id,
                            "authors": [], "year": None})
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            extraction = ExtractionService(store, config, FakeRunner())
            proposal_id = CrossPaperAnalyzer(store, extraction).analyze(["paper-a", "paper-b"])
            self.assertEqual(store.get("proposal", proposal_id)["source"]["source_type"],
                             "cross_paper_analysis")

    def test_requires_two_papers(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            with self.assertRaises(ValueError):
                CrossPaperAnalyzer(store).analyze(["paper-a"])

    def test_external_analysis_excludes_private_knowledge_context(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            for paper_id in ("paper-a", "paper-b"):
                store.save({"id": paper_id, "type": "paper", "title": "Graph Mamba",
                            "authors": [], "year": None, "notes_visibility": "private"})
            store.save({"id": "idea-private", "type": "idea",
                        "text": "Graph Mamba secret researcher idea", "visibility": "private"})
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("external", "https://api.example.invalid/v1", "m", "key", "openai_compatible")
            extraction = ExtractionService(store, config, FakeRunner())
            CrossPaperAnalyzer(store, extraction).analyze(["paper-a", "paper-b"], "external")
            request = extraction.queue.list()[0]
            self.assertNotIn("secret researcher idea", request["input"]["prompt"])

    def test_explicit_private_external_permission_marks_request_private(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            for paper_id in ("paper-a", "paper-b"):
                store.save({"id": paper_id, "type": "paper", "title": "Graph Mamba",
                            "authors": [], "year": None, "notes_visibility": "private"})
            store.save({"id": "idea-private", "type": "idea",
                        "text": "Graph Mamba secret researcher idea", "visibility": "private"})
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("external", "https://api.example.invalid/v1", "m", "key", "openai_compatible")
            extraction = ExtractionService(store, config, FakeRunner())
            CrossPaperAnalyzer(store, extraction).analyze(
                ["paper-a", "paper-b"], "external", allow_private_external=True
            )
            request = extraction.queue.list()[0]
            self.assertTrue(request["input"]["private"])
            self.assertIn("secret researcher idea", request["input"]["prompt"])

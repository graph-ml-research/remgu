# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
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


class TestExtractionService(unittest.TestCase):
    """Ensure article claims/results and researcher comments/ideas stay distinct."""

    def _paper(self, store, paper_id="paper-a", visibility="shared"):
        paper = {"id": paper_id, "type": "paper", "title": "Graph paper",
                 "authors": ["A"], "year": 2025, "visibility": visibility}
        store.save(paper)
        path = store.entity_path("paper", paper_id).with_name("paper.md")
        path.write_text("# Article text\n\n## Researcher notes\nprivate note", encoding="utf-8")
        return paper

    def test_paper_extraction_creates_proposal_only(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            self._paper(store)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            response = json.dumps({
                "concepts": [{"name": "Graph Mamba"}],
                "claims": [{"text": "The authors claim a gain", "source": {"section": "Results"}}],
                "results": [{"text": "Measured gain"}],
                "relations": [],
            })
            service = ExtractionService(store, config, FakeRunner(response))
            proposal_id = service.extract_paper("paper-a")
            self.assertIsNone(store.get("concept", "candidate-concept-"))
            self.assertEqual(len(store.list("concept")), 0)
            proposal = store.get("proposal", proposal_id)
            self.assertEqual(proposal["status"], "proposed")
            entities = proposal["payload"]["entities"]
            self.assertEqual({item["type"] for item in entities}, {"concept", "claim", "result"})
            claim = next(item for item in entities if item["type"] == "claim")
            self.assertEqual(claim["paper_id"], "paper-a")
            self.assertEqual(claim["provenance"]["review_status"], "unreviewed")

    def test_paper_extraction_rejects_researcher_ideas_in_article_result(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            self._paper(store)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            service = ExtractionService(store, config, FakeRunner('{"ideas":[{"text":"idea"}]}'))
            with self.assertRaises(ValueError):
                service.extract_paper("paper-a")

    def test_private_notes_require_local_provider_or_explicit_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            self._paper(store)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("external", "https://api.example.invalid/v1", "m", "key", "openai_compatible")
            service = ExtractionService(store, config, FakeRunner('{"comments":[],"ideas":[]}'))
            with self.assertRaises(PermissionError):
                service.extract_comments("paper-a", "external")

    def test_external_paper_extraction_excludes_private_ontology_context(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            self._paper(store)
            store.save({"id": "idea-private", "type": "idea",
                        "text": "Graph paper confidential idea", "visibility": "private"})
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("external", "https://api.example.invalid/v1", "m", "key", "openai_compatible")
            runner = FakeRunner('{"concepts":[]}')
            service = ExtractionService(store, config, runner)
            service.extract_paper("paper-a", "external")
            request = service.queue.list()[0]
            self.assertNotIn("confidential idea", request["input"]["prompt"])
            self.assertFalse(request["input"]["private"])

    def test_remote_ollama_is_not_considered_local(self):
        self.assertFalse(ExtractionService._is_local_provider({
            "type": "ollama", "base_url": "http://remote-host:11434"
        }))
        self.assertTrue(ExtractionService._is_local_provider({
            "type": "ollama", "base_url": "http://127.0.0.1:11434"
        }))

    def test_invalid_llm_json_is_preserved_and_queue_marks_failure(self):
        from remgu.knowledge.llm_request_runner import LLMRequestRunner

        class InvalidProvider:
            """Return malformed JSON to exercise extraction failure handling."""

            def generate_structured(self, prompt, temperature=0.0, max_tokens=4000):
                return "{not-json"

            def generate(self, prompt, temperature=0.0, max_tokens=4000):
                return "{not-json"

        class InvalidFactory:
            """Return the deterministic invalid provider."""

            def create(self, settings):
                return InvalidProvider()

        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            self._paper(store)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            runner = LLMRequestRunner(directory, config, InvalidFactory())
            service = ExtractionService(store, config, runner)
            with self.assertRaises(ValueError):
                service.extract_paper("paper-a")
            request = service.queue.list()[0]
            self.assertEqual(request["status"], "failed")
            response_path = Path(request["response_file"])
            self.assertEqual(response_path.read_text(encoding="utf-8"), "{not-json")
            self.assertEqual(store.list("proposal"), [])

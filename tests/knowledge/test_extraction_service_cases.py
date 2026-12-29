"""Tests for structured extraction into proposals without canonical mutation."""

import json

import tempfile

import unittest

from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.extraction_service import ExtractionService

from .fake_extraction_runner import FakeRunner


class TestExtractionService(unittest.TestCase):
    def _capture_proposal(self, task, provider, prompt, source):
        self.captured_proposal.update(task=task, prompt=prompt, source=source)
        return "proposal-pdf"

    def _capture_material_proposal(self, task, provider, prompt, source):
        self.captured_material.update(task=task, prompt=prompt, source=source)
        return "proposal-001"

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
            runner = FakeRunner(response)
            service = ExtractionService(store, config, runner)
            proposal_id = service.extract_paper("paper-a")
            self.assertEqual(len(runner.request_ids), 1)
            self.assertEqual(len(service.queue.list()), 1)
            self.assertIsNone(store.get("concept", "candidate-concept-"))
            self.assertEqual(len(store.list("concept")), 0)
            proposal = store.get("proposal", proposal_id)
            self.assertEqual(proposal["status"], "proposed")
            entities = proposal["payload"]["entities"]
            self.assertEqual({item["type"] for item in entities}, {"concept", "claim", "result"})
            claim = next(item for item in entities if item["type"] == "claim")
            self.assertEqual(claim["paper_id"], "paper-a")
            self.assertEqual(claim["provenance"]["review_status"], "unreviewed")

    def test_discovery_pdf_text_is_passed_to_paper_extraction(self):
        from remgu.knowledge.research_discovery import ResearchMaterialManager
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            manager = ResearchMaterialManager(directory)
            paper = manager.register(
                "paper", "PDF-only research article",
                url="https://example.org/article.pdf", representation_type="pdf",
                text="INTRODUCTION\nA distinctive extracted PDF passage.\nMETHODS\nA new method.",
                visibility="shared",
            )
            store = KnowledgeStore(directory)
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            service = ExtractionService(store, config, FakeRunner('{"concepts":[]}'))
            self.captured_proposal = {}
            with patch.object(service, "_execute_proposal", side_effect=self._capture_proposal):
                proposal_id = service.extract_paper(paper["id"])
            self.assertEqual(proposal_id, "proposal-pdf")
            self.assertIn("A distinctive extracted PDF passage", self.captured_proposal["prompt"])
            self.assertIn("A new method", self.captured_proposal["prompt"])
            self.assertEqual(self.captured_proposal["source"]["source_type"], "research_discovery_paper")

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

        from .invalid_extraction_provider import InvalidProvider

        from .invalid_extraction_factory import InvalidFactory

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

    def test_material_extraction_uses_proposal_path_and_preserves_source(self):
        from remgu import ResearchMaterialManager
        with tempfile.TemporaryDirectory() as directory:
            material = ResearchMaterialManager(directory).register(
                "discussion", "Seminar", text="We observed a possible mechanism."
            )
            store = KnowledgeStore(directory)
            service = ExtractionService(store)
            service._provider_for_task = lambda task, provider: "local"
            service.config.get_provider = lambda name: {"type": "ollama"}
            self.captured_material = {}
            from unittest.mock import patch
            with patch.object(service, "_execute_proposal", side_effect=self._capture_material_proposal):
                proposal_id = service.extract_material(material["id"])
            self.assertEqual(proposal_id, "proposal-001")
            self.assertEqual(self.captured_material["source"]["material_id"], material["id"])
            self.assertEqual(self.captured_material["source"]["source_type"], "discussion")
            self.assertIn("possible mechanism", self.captured_material["prompt"])

    def test_material_extraction_provenance_uses_material_id(self):
        from remgu import ResearchMaterialManager
        with tempfile.TemporaryDirectory() as directory:
            service = ExtractionService(KnowledgeStore(directory))
            source = {"material_id": "discussion-42", "source_type": "discussion"}
            payload = service._normalize_payload(
                {"claims": [{"text": "A claim from the discussion"}],
                 "ideas": [{"text": "A research idea"}]}, source
            )
            for entity in payload["entities"]:
                self.assertEqual(entity["provenance"]["source_id"], "discussion-42")
                self.assertEqual(entity["provenance"]["source_type"], "discussion")
            claim = next(item for item in payload["entities"] if item["type"] == "claim")
            self.assertNotIn("paper_id", claim)

    def test_paper_prompt_requests_complete_review_in_one_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            service = ExtractionService(KnowledgeStore(directory))
            prompt = service._paper_prompt(
                {"id": "paper-1", "title": "A paper", "abstract": "Author abstract"},
                "Article body", {},
            )
            self.assertIn("one complete pass", prompt)
            self.assertIn("critical_review", prompt)
            self.assertIn("baseline_value", prompt)
            self.assertIn("key_formulas", prompt)
            self.assertIn("author_abstract", prompt)

    def test_structured_review_fields_are_preserved_in_proposal_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            service = ExtractionService(KnowledgeStore(directory))
            data = {
                "metadata": {"author_abstract": "Original abstract"},
                "short_explanation": "A short explanation.",
                "summary": {"key_idea": "A new idea"},
                "key_formulas": [{"latex": "x+y", "meaning": "sum"}],
                "experiments": [{"dataset": "Wiki", "metric": "perplexity",
                                 "baseline_value": 30.0, "proposed_value": 25.0}],
                "critical_review": {"contribution": "A method"},
                "interpretations": ["Possible implication"],
                "analysis_status": {"summary": "complete"},
                "concepts": [{"name": "Test concept"}],
            }
            payload = service._normalize_payload(data, {"paper_id": "paper-1", "source_type": "paper"})
            self.assertEqual(payload["metadata"]["author_abstract"], "Original abstract")
            self.assertEqual(payload["experiments"][0]["proposed_value"], 25.0)
            self.assertEqual(payload["critical_review"]["contribution"], "A method")
            self.assertEqual(payload["entities"][0]["type"], "concept")

    def test_discovery_paper_extraction_rejects_researcher_ideas(self):
        with tempfile.TemporaryDirectory() as directory:
            service = ExtractionService(KnowledgeStore(directory))
            with self.assertRaisesRegex(ValueError, "researcher ideas"):
                service._normalize_payload(
                    {"ideas": [{"text": "Not a researcher note"}]},
                    {"paper_id": "paper-1", "source_type": "research_discovery_paper"},
                )


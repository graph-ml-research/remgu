"""Tests for bounded Research UI data endpoints."""
import tempfile
import unittest
from types import SimpleNamespace

from remgu import KnowledgeStore, ResearchUIServer
from remgu.research_ui_handler import ResearchUIRequestHandler


class TestResearchUIApi(unittest.TestCase):
    """Verify server-side filtering, pagination and evidence-aware graph data."""

    def test_records_endpoint_filters_and_paginates_on_server(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            for index in range(5):
                store.save({"id": f"concept-{index}", "type": "concept",
                            "name": f"Concept {index}", "status": "active" if index < 3 else "archived"})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._records_page(
                fake, {"type": ["concept"], "status": ["active"], "offset": ["1"], "limit": ["1"]})
            self.assertEqual(result["total"], 3)
            self.assertEqual(len(result["records"]), 1)
            self.assertEqual(result["records"][0]["id"], "concept-1")

    def test_graph_endpoint_returns_neighbor_edges_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "a", "type": "concept", "name": "A"})
            store.save({"id": "b", "type": "concept", "name": "B"})
            store.save({"id": "c", "type": "concept", "name": "C"})
            store.save({"id": "edge-ab", "type": "relation", "source": "a",
                        "predicate": "related", "target": "b",
                        "evidence": {"quote": "Evidence excerpt"}})
            store.save({"id": "edge-bc", "type": "relation", "source": "b",
                        "predicate": "part_of", "target": "c"})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._graph_data(fake, {"concept_id": ["a"]})
            self.assertEqual({item["id"] for item in result["nodes"]}, {"a", "b"})
            self.assertEqual(result["edges"][0]["evidence"]["quote"], "Evidence excerpt")
            self.assertEqual(result["groups"][0]["node_ids"], ["a", "b"])


    def test_graph_filters_relation_types_and_expands_multiple_levels(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            for item_id in ("a", "b", "c", "d"):
                store.save({"id": item_id, "type": "concept", "name": "Node " + item_id})
            store.save({"id": "ab", "type": "relation", "source": "a",
                        "predicate": "is_a", "target": "b"})
            store.save({"id": "bc", "type": "relation", "source": "b",
                        "predicate": "is_a", "target": "c"})
            store.save({"id": "bd", "type": "relation", "source": "b",
                        "predicate": "related", "target": "d"})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._graph_data(
                fake, {"concept_id": ["a"], "depth": ["2"], "relation_type": ["is_a"]})
            self.assertEqual({item["id"] for item in result["nodes"]}, {"a", "b", "c"})
            self.assertEqual({item["id"] for item in result["edges"]}, {"ab", "bc"})

    def test_graph_search_filter_is_applied_server_side(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "a", "type": "concept", "name": "Neural memory"})
            store.save({"id": "b", "type": "concept", "name": "Graph search"})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._graph_data(fake, {"q": ["neural"]})
            self.assertEqual([item["id"] for item in result["nodes"]], ["a"])


    def test_usage_summary_supports_date_ranges_and_unknown_costs(self):
        from remgu.knowledge.llm_request_queue import LLMRequestQueue
        with tempfile.TemporaryDirectory() as directory:
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("local", "model", "paper_extraction", {"prompt": "x"})
            queue.update_status(request_id, "completed", usage={"prompt_tokens": 12,
                                                                  "completion_tokens": 7},
                                cost=None, cost_unknown=True)
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._usage_summary(fake, {})
            self.assertEqual(result["totals"]["requests"], 1)
            self.assertEqual(result["unknown_cost_requests"], 1)
            self.assertEqual(result["totals"]["input_tokens"], 12)
            excluded = ResearchUIRequestHandler._usage_summary(
                fake, {"since": ["2030-01-01"], "until": ["2030-01-02"]})
            self.assertEqual(excluded["totals"]["requests"], 0)
            with self.assertRaises(ValueError):
                ResearchUIRequestHandler._usage_summary(fake, {"since": ["bad-date"]})


    def test_material_deep_link_expands_record_without_filtering_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-deep-link", "type": "paper", "title": "Deep linked paper"})
            store.save({"id": "concept-visible", "type": "concept", "name": "Visible concept"})
            store.save({"id": "proposal-visible", "type": "proposal", "status": "proposed"})
            store.save({"id": "note-visible", "type": "hypothesis", "text": "Visible note"})
            page = ResearchUIServer(directory).build_page("paper-deep-link")
            content = page.read_text(encoding="utf-8")
            self.assertIn('data-selected-material="paper-deep-link"', content)
            self.assertIn("if(document.body.dataset.selectedMaterial===record.id){article.open=true;}", content)
            self.assertNotIn("search.value=document.body.dataset.selectedMaterial", content)
            self.assertNotIn("typeFilter.value='material'", content)

            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._records_page(fake, {})
            visible_ids = {record["id"] for record in result["records"]}
            self.assertTrue({"paper-deep-link", "concept-visible", "proposal-visible", "note-visible"}
                            .issubset(visible_ids))


    def test_entity_card_exposes_bidirectional_research_links(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "Concept A"})
            store.save({"id": "paper-a", "type": "paper", "title": "Paper A"})
            store.save({"id": "claim-a", "type": "claim", "text": "A claim", "concept_id": "concept-a",
                        "material_id": "paper-a"})
            store.save({"id": "result-a", "type": "result", "name": "Result A",
                        "concepts": ["concept-a"], "paper_id": "paper-a"})
            store.save({"id": "relation-a", "type": "relation", "source": "concept-a",
                        "predicate": "related", "target": "concept-b"})
            store.save({"id": "note-a", "type": "hypothesis", "text": "Check this",
                        "linked_concepts": ["concept-a"], "linked_materials": ["paper-a"]})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            concept = ResearchUIRequestHandler._entity_card(
                fake, "/api/entity/concept/concept-a")
            linked = {(item["type"], item["id"]) for item in concept["links"]}
            self.assertIn(("claim", "claim-a"), linked)
            self.assertIn(("result", "result-a"), linked)
            self.assertIn(("relation", "relation-a"), linked)
            self.assertIn(("hypothesis", "note-a"), linked)
            paper = ResearchUIRequestHandler._entity_card(fake, "/api/entity/paper/paper-a")
            paper_links = {(item["type"], item["id"]) for item in paper["links"]}
            self.assertIn(("claim", "claim-a"), paper_links)
            self.assertIn(("result", "result-a"), paper_links)
            self.assertIn(("hypothesis", "note-a"), paper_links)


    def test_paper_card_returns_structured_scientific_review_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-review", "type": "paper", "title": "Reviewed paper"})
            store.save({"id": "proposal-review", "type": "proposal", "status": "proposed",
                        "source": {"paper_id": "paper-review"}, "payload": {
                            "metadata": {"author_abstract": "Original abstract"},
                            "short_explanation": "Short overview",
                            "summary": {"key_idea": "Testable hypothesis", "method": "Two-stage method"},
                            "experiments": [{"dataset": "Dataset A", "metric": "F1",
                                             "baseline_value": 0.7, "proposed_value": 0.8,
                                             "evidence": "Table 1"}],
                            "entities": [
                                {"id": "concept-review", "type": "concept", "name": "Concept A"},
                                {"id": "method-review", "type": "method", "name": "Method A"},
                                {"id": "dataset-review", "type": "dataset", "name": "Dataset A"},
                                {"id": "relation-review", "type": "relation", "source": "concept-review",
                                 "predicate": "uses", "target": "method-review"},
                            ],
                        }})
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._entity_card(fake, "/api/entity/paper/paper-review")
            review = result["research_review"]
            self.assertEqual(review["summary"]["key_idea"], "Testable hypothesis")
            self.assertEqual(review["experiments"][0]["dataset"], "Dataset A")
            self.assertEqual(review["entities"][0]["name"], "Concept A")
            self.assertEqual(review["proposals_count"], 1)

    def test_paper_card_renders_named_research_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            page = ResearchUIServer(directory).build_page()
            content = page.read_text(encoding="utf-8")
            for heading in ("Main ideas and hypotheses", "Methods and architecture",
                            "Datasets and experimental setup", "Results and findings",
                            "Key concepts", "Concept map", "All extracted relations"):
                self.assertIn(heading, content)
            self.assertIn("renderResearchReview", content)

    def test_discovery_material_has_a_navigable_entity_card(self):
        from remgu.knowledge.research_material_manager import ResearchMaterialManager
        with tempfile.TemporaryDirectory() as directory:
            ResearchMaterialManager(directory).register("paper", "Discovery paper", material_id="discovery-paper")
            fake = SimpleNamespace(ui_server=ResearchUIServer(directory))
            result = ResearchUIRequestHandler._entity_card(
                fake, "/api/entity/paper/discovery-paper")
            self.assertEqual(result["entity"]["title"], "Discovery paper")
            self.assertEqual(result["entity_id"], "discovery-paper")

    def test_page_exposes_server_filtering_and_review_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "Concept A"})
            store.save({"id": "proposal-a", "type": "proposal", "payload": {"entities": [
                {"id": "new-concept", "type": "concept", "name": "New concept"}]},
                "match_candidates": {"new-concept": [{"candidate_id": "concept-a", "score": 0.8}]}})
            page = ResearchUIServer(directory).build_page()
            content = page.read_text(encoding="utf-8")
            self.assertIn("/api/records?", content)
            self.assertIn("/api/entity/", content)
            self.assertIn("Open connected card", content)
            self.assertIn("entity_type", content)
            self.assertIn("fetch('/api/graph?'+params)", content)
            self.assertIn("/api/llm/usage", content)
            self.assertIn("/api/proposal/review", content)
            self.assertIn("data-proposal-review=\"accept\"", content)
            self.assertIn("data-review=\"create_relation\"", content)
            self.assertIn("graph-zoom-in", content)
            self.assertIn("graph-relation", content)
            self.assertIn("graph-depth", content)
            self.assertIn("graph-node-type", content)
            self.assertIn("graph-groups", content)
            self.assertIn("Hide ${item.type}", content)
            self.assertIn("/api/hypothesis/link", content)
            self.assertIn("usage-since", content)
            self.assertIn("usage-until", content)
            self.assertIn("literature-type", content)
            self.assertIn("literature-year-from", content)

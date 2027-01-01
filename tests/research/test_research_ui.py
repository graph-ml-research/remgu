"""Tests for the local Research UI page renderer."""

import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from remgu import KnowledgeStore, ResearchUIServer
from remgu.research_ui_handler import ResearchUIRequestHandler


class TestResearchUIServer(unittest.TestCase):
    """Verify the generated page reflects workspace records safely."""

    def test_build_page_lists_records_and_escapes_user_content(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-1", "type": "paper", "title": "A <safe> paper"})
            store.save({"id": "proposal-1", "type": "proposal", "status": "proposed"})
            store.save({"id": "hypothesis-1", "type": "hypothesis", "text": "Test an idea"})
            store.save({"id": "concept-1", "type": "concept", "name": "Graph learning"})
            store.save({"id": "relation-1", "type": "relation", "predicate": "related"})
            page = ResearchUIServer(directory).build_page("paper-1")
            content = Path(page).read_text(encoding="utf-8")
            self.assertIn("A &lt;safe&gt; paper", content)
            self.assertIn("proposal-1", content)
            self.assertIn("Test an idea", content)
            self.assertIn("Graph learning", content)
            self.assertIn("Ontology relations", content)
            self.assertIn("Selected material: paper-1", content)
            self.assertNotIn("<safe>", content)
            self.assertIn('id="record-search"', content)
            self.assertIn("addEventListener('input'", content)
            self.assertIn("<details>", content)
            self.assertIn("&quot;title&quot;: &quot;A &lt;safe&gt; paper&quot;", content)


    def test_workspace_records_render_safe_source_links(self):
        """Expose DOI and nested source URLs as clickable links in record details."""
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({
                "id": "paper-links",
                "type": "paper",
                "title": "Linked paper",
                "doi": "10.1234/example",
                "url": "https://example.org/paper",
                "representations": [
                    {"type": "pdf", "source_url": "https://example.org/paper.pdf"}
                ],
            })
            page = ResearchUIServer(directory).build_page()
            content = Path(page).read_text(encoding="utf-8")
            self.assertIn("function appendRecordLinks(container,record)", content)
            self.assertIn("appendRecordLinks(article,record)", content)
            self.assertIn("appendRecordLinks(panel,data.entity)", content)
            self.assertIn("https://doi.org/", content)
            self.assertIn("noopener noreferrer", content)
            self.assertIn("['http:','https:'].includes(parsed.protocol)", content)
            self.assertIn(".replace('https://doi.org/','')", content)
            self.assertNotIn(r"replace(/^https?:\\\\/\\\\/", content)

    def test_material_card_shows_bibliography_and_research_state(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-card", "type": "paper", "title": "Card paper",
                        "authors": ["A. Author"], "year": 2024, "venue": "TestConf",
                        "doi": "10.1234/example", "text": "Full text", "analysis_status": "complete"})
            paper_text = store.entity_path("paper", "paper-card").with_name("paper.md")
            paper_text.write_text("A stored source-text excerpt.", encoding="utf-8")
            store.save({"id": "concept-card", "type": "concept", "name": "A concept",
                        "paper_id": "paper-card"})
            store.save({"id": "relation-card", "type": "relation", "source": "concept-card",
                        "target": "concept-card", "predicate": "related", "paper_id": "paper-card"})
            store.save({"id": "proposal-card", "type": "proposal", "source": {"paper_id": "paper-card"},
                        "payload": {"entities": []}})
            page = ResearchUIServer(directory).build_page()
            content = page.read_text(encoding="utf-8")
            self.assertIn("A. Author", content)
            self.assertIn("DOI: 10.1234/example", content)
            self.assertIn("analysis: complete", content)
            self.assertIn("entities: 1", content)
            self.assertIn("relations: 1", content)
            self.assertIn("proposals: 1", content)
            self.assertIn("Stored source text / notes preview", content)
            self.assertIn("A stored source-text excerpt.", content)
            self.assertIn("Analysis history", content)
            self.assertIn("proposal-card", content)

    def test_page_exposes_contextual_note_links_and_integrated_simulator(self):
        with tempfile.TemporaryDirectory() as directory:
            page = ResearchUIServer(directory).build_page()
            content = Path(page).read_text(encoding="utf-8")
            self.assertIn("note-context", content)
            self.assertIn("linked_relations", content)
            self.assertIn("activeEntity.type==='concept'", content)
            self.assertIn("activeEntity.type==='relation'", content)
            self.assertIn('id="simulator-panel"', content)
            self.assertIn("/api/simulation/run", content)
            self.assertIn("sim-edge", content)

    def test_article_review_uses_compact_overview_and_interactive_concept_map(self):
        """Keep article cards focused while retaining expandable technical data."""
        with tempfile.TemporaryDirectory() as directory:
            page = ResearchUIServer(directory).build_page()
            content = page.read_text(encoding="utf-8")
            self.assertIn("KEY CONTRIBUTION", content)
            self.assertIn("Concept map", content)
            self.assertIn("Show all details", content)
            self.assertIn("Source and extraction metadata", content)
            self.assertIn("mouseenter", content)
            self.assertIn("keydown", content)
            self.assertIn("Full analysis, evidence and source metadata", content)
            self.assertNotIn("6. Relation graph", content)
            self.assertIn("function addCompactSection", content)
            self.assertIn("function renderConceptMap", content)
            self.assertIn("function renderSynthesis", content)
            self.assertIn("Generate AI synthesis", content)
            self.assertIn("synthesis_article_relations", content)
            self.assertIn("ai-synthesis-section", content)
            self.assertIn("Regenerate AI synthesis", content)
            self.assertIn("concept-node rect", content)
            self.assertIn("concept-edge", content)
            self.assertIn("marker-end", content)
            self.assertIn("edge-label", content)
            self.assertIn("ranked.slice(0,40)", content)
            self.assertIn("concept-edge.inferred", content)
            self.assertIn("concept-edge.candidate", content)
            self.assertIn("Evidence status:", content)
            self.assertIn("Isolated concepts are retained", content)
            self.assertIn("concept-highlight", content)
            self.assertIn("height:142px;min-height:142px;max-height:142px", content)
            self.assertIn("Importance ", content)

    def test_concept_map_uses_orthogonal_routes_and_formula_details(self):
        """Keep graph routing and concept-linked formula explanations available."""
        with tempfile.TemporaryDirectory() as directory:
            page = ResearchUIServer(directory).build_page()
            content = Path(page).read_text(encoding="utf-8")
            self.assertIn("roundedPath", content)
            self.assertIn("laneCandidates", content)
            self.assertIn("pathClear", content)
            self.assertIn("edge-label-bg", content)
            self.assertIn("appendFormulaDetails", content)
            self.assertIn("relatedFormulas", content)
            self.assertIn("formatFormulaText", content)
            self.assertIn("dataset.originalText", content)
            self.assertIn("formula.variables", content)

    def test_formula_formatter_emits_valid_backslash_literal(self):
        """Keep the generated formula formatter's JavaScript string literal valid."""
        with tempfile.TemporaryDirectory() as directory:
            page = ResearchUIServer(directory).build_page()
            content = Path(page).read_text(encoding="utf-8")
            self.assertIn(r"text.replaceAll('\\'+name,symbol)", content)

    def test_existing_remgu_server_is_reused_only_when_runtime_matches(self):
        """Reuse a running UI only when its API handler matches this installation."""
        from io import BytesIO

        page_response = BytesIO(b"<html><title>ReMgu Research</title></html>")
        page_response.__enter__ = lambda: page_response
        page_response.__exit__ = lambda *args: False
        runtime_response = BytesIO(json.dumps({
            "runtime_id": ResearchUIRequestHandler.RUNTIME_ID
        }).encode("utf-8"))
        runtime_response.__enter__ = lambda: runtime_response
        runtime_response.__exit__ = lambda *args: False
        server = ResearchUIServer(".", port=8765)
        with patch(
            "remgu.research_ui.urllib.request.urlopen",
            side_effect=[page_response, runtime_response],
        ), patch("builtins.print") as output:
            self.assertTrue(server._reuse_running_server(open_browser=False))
        output.assert_called_once_with(
            "ReMgu Research UI is already running: http://127.0.0.1:8765/", flush=True
        )

    def test_outdated_remgu_server_is_not_reused(self):
        """Reject an old ReMgu process even when its page title looks current."""
        from io import BytesIO

        page_response = BytesIO(b"<html><title>ReMgu Research</title></html>")
        page_response.__enter__ = lambda: page_response
        page_response.__exit__ = lambda *args: False
        runtime_response = BytesIO(b'{"runtime_id":"outdated-runtime"}')
        runtime_response.__enter__ = lambda: runtime_response
        runtime_response.__exit__ = lambda *args: False
        server = ResearchUIServer(".", port=8765)
        with patch(
            "remgu.research_ui.urllib.request.urlopen",
            side_effect=[page_response, runtime_response],
        ):
            self.assertFalse(server._reuse_running_server(open_browser=False))

    def test_unrelated_server_is_not_reused(self):
        """Leave a port conflict visible when its page is not the ReMgu UI."""
        from io import BytesIO

        response = BytesIO(b"<html><title>Other service</title></html>")
        response.__enter__ = lambda: response
        response.__exit__ = lambda *args: False
        server = ResearchUIServer(".", port=8765)
        with patch("remgu.research_ui.urllib.request.urlopen", return_value=response):
            self.assertFalse(server._reuse_running_server(open_browser=False))

    def test_selected_material_does_not_filter_workspace_records(self):
        """Keep all workspace record types visible when a material is selected."""
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({
                "id": "paper-1",
                "type": "paper",
                "title": "Selected paper",
            })
            store.save({
                "id": "concept-1",
                "type": "concept",
                "name": "Workspace concept",
            })
            store.save({
                "id": "relation-1",
                "type": "relation",
                "predicate": "related",
            })
            store.save({
                "id": "proposal-1",
                "type": "proposal",
                "status": "proposed",
            })
            store.save({
                "id": "hypothesis-1",
                "type": "hypothesis",
                "text": "Workspace hypothesis",
            })

            page = ResearchUIServer(directory).build_page("paper-1")
            content = Path(page).read_text(encoding="utf-8")

            self.assertIn("Selected paper", content)
            self.assertIn("Workspace concept", content)
            self.assertIn("Ontology relations", content)
            self.assertIn("proposal-1", content)
            self.assertIn("Workspace hypothesis", content)

            self.assertNotIn(
                "search.value=document.body.dataset.selectedMaterial",
                content,
            )
            self.assertNotIn(
                "typeFilter.value='material'",
                content,
            )
            self.assertIn(
                "if(document.body.dataset.selectedMaterial===record.id)",
                content,
            )
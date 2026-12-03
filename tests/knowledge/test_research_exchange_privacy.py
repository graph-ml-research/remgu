# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for transitive, privacy-aware Research Exchange bundles."""
import tempfile
import unittest
import zipfile
import yaml
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.research_exchange import ResearchExchange
from remgu.knowledge.knowledge_validator import KnowledgeValidator
from remgu.knowledge.proposal_manager import ProposalManager


class TestResearchExchangePrivacy(unittest.TestCase):
    """Ensure private references and unrelated experiment runs do not leak."""

    def test_transitive_closure_and_private_reference_sanitization(self):
        with tempfile.TemporaryDirectory() as source_dir, tempfile.TemporaryDirectory() as target_dir:
            source = KnowledgeStore(source_dir)
            source.save({"id": "concept-a", "type": "concept", "name": "Concept"})
            source.save({"id": "paper-a", "type": "paper", "title": "Paper",
                         "authors": [], "year": None, "visibility": "public",
                         "concepts": [{"concept_id": "concept-a"}],
                         "comments": ["comment-private"]})
            source.save({"id": "comment-private", "type": "comment", "text": "Private note",
                         "paper_id": "paper-a", "visibility": "private"})
            ProposalManager(source).create({"payload": {"entities": [
                {"id": "idea-in-proposal", "type": "idea", "text": "Unreviewed"}
            ]}})
            bundle = Path(source_dir) / "exchange.zip"
            ResearchExchange(source).export(bundle)
            with zipfile.ZipFile(bundle) as archive:
                names = archive.namelist()
                self.assertIn("knowledge/concept/concept-a.yaml", names)
                self.assertNotIn("knowledge/comment/comment-private.yaml", names)
                self.assertFalse(any("/proposal/" in name for name in names))
                manifest = yaml.safe_load(archive.read("manifest.yaml"))
                self.assertEqual(manifest["entity_count"], 2)
                paper = yaml.safe_load(archive.read("knowledge/paper/paper-a.yaml"))
                self.assertEqual(paper["comments"], [])
            target = KnowledgeStore(target_dir)
            plan = ResearchExchange(target).import_bundle(bundle, dry_run=True)
            self.assertEqual(len(plan["created"]), 2)
            ResearchExchange(target).import_bundle(bundle)
            self.assertEqual(KnowledgeValidator(target).validate(), [])

    def test_addressed_archive_contains_only_hypothesis_linked_runs(self):
        with tempfile.TemporaryDirectory() as source_dir, tempfile.TemporaryDirectory() as target_dir:
            source = KnowledgeStore(source_dir)
            source.save({"id": "person-a", "type": "person", "name": "Student"})
            source.save({"id": "project-a", "type": "project", "name": "Graph project"})
            source.save({"id": "idea-a", "type": "idea", "text": "Idea", "visibility": "shared",
                         "applies_to": {"people": ["person-a"], "projects": ["project-a"]}})
            source.save({"id": "hypothesis-a", "type": "hypothesis", "text": "Test",
                         "visibility": "shared", "derived_from": ["idea-a"],
                         "project_id": "project-a",
                         "applies_to": {"people": ["person-a"], "projects": ["project-a"]},
                         "experiments": ["run-001"]})
            run_dir = Path(source_dir) / "runs" / "run-001"
            run_dir.mkdir(parents=True)
            (run_dir / "run.yaml").write_text("run_id: run-001\n", encoding="utf-8")
            other_dir = Path(source_dir) / "runs" / "run-002"
            other_dir.mkdir(parents=True)
            (other_dir / "run.yaml").write_text("run_id: run-002\n", encoding="utf-8")
            experiment_archive = Path(source_dir) / "experiments.zip"
            with zipfile.ZipFile(experiment_archive, "w") as archive:
                archive.writestr("research-archive/README.md", "all runs")
                archive.writestr("research-archive/report.md", "run-001 and run-002")
                archive.writestr("research-archive/runs/run-001/run.yaml", "run_id: run-001")
                archive.writestr("research-archive/runs/run-002/run.yaml", "run_id: run-002")
            bundle = Path(source_dir) / "student.zip"
            ResearchExchange(source).export(bundle, person="person-a", project="project-a",
                                             experiment_archive=experiment_archive)
            with zipfile.ZipFile(bundle) as archive:
                nested = zipfile.ZipFile(__import__("io").BytesIO(archive.read("experiments/research-archive.zip")))
                nested_names = nested.namelist()
                self.assertIn("research-archive/runs/run-001/run.yaml", nested_names)
                self.assertNotIn("research-archive/runs/run-002/run.yaml", nested_names)
                self.assertNotIn("research-archive/report.md", nested_names)
            target = KnowledgeStore(target_dir)
            ResearchExchange(target).import_bundle(bundle)
            self.assertTrue((Path(target_dir) / "runs" / "run-001" / "run.yaml").is_file())
            self.assertFalse((Path(target_dir) / "runs" / "run-002" / "run.yaml").exists())
            self.assertEqual(KnowledgeValidator(target).validate(), [])

    def test_conflicting_paper_notes_become_review_proposal(self):
        with tempfile.TemporaryDirectory() as sender_dir, tempfile.TemporaryDirectory() as receiver_dir:
            sender = KnowledgeStore(sender_dir)
            sender.save({"id": "paper-a", "type": "paper", "title": "Paper",
                         "authors": [], "year": None, "visibility": "shared",
                         "notes_visibility": "shared"})
            sender.entity_path("paper", "paper-a").with_name("paper.md").write_text("remote notes", encoding="utf-8")
            bundle = Path(sender_dir) / "notes.zip"
            ResearchExchange(sender).export(bundle)

            receiver = KnowledgeStore(receiver_dir)
            receiver.save({"id": "paper-a", "type": "paper", "title": "Paper",
                           "authors": [], "year": None, "visibility": "shared",
                           "notes_visibility": "shared"})
            local_notes = receiver.entity_path("paper", "paper-a").with_name("paper.md")
            local_notes.write_text("local notes", encoding="utf-8")
            exchange = ResearchExchange(receiver)
            preview = exchange.import_bundle(bundle, dry_run=True)
            self.assertEqual(len(preview["proposals"]), 1)
            plan = exchange.import_bundle(bundle)
            proposal_id = plan["proposals"][0]
            self.assertEqual(local_notes.read_text(encoding="utf-8"), "local notes")
            with self.assertRaises(FileExistsError):
                ProposalManager(receiver).review(
                    proposal_id, "accept", selected_items=[f"paper-notes-revision-{proposal_id.rsplit('-', 1)[-1]}"]
                )
            proposal = receiver.get("proposal", proposal_id)
            revision_id = proposal["payload"]["paper_notes_revisions"][0]["id"]
            ProposalManager(receiver).review(proposal_id, "accept", selected_items=[revision_id],
                                             replace_existing=True)
            self.assertEqual(local_notes.read_text(encoding="utf-8"), "remote notes")

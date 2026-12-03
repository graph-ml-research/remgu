# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for typed references and ReMgu run links."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_validator import KnowledgeValidator


class TestKnowledgeValidatorTypes(unittest.TestCase):
    """Check reference types, relation compatibility and external run references."""

    def test_mistyped_concept_reference_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "paper-a", "type": "paper", "title": "A", "authors": [], "year": None})
            store.save({"id": "instance-a", "type": "instance", "name": "Instance",
                        "concept_ids": ["paper-a"]})
            errors = KnowledgeValidator(store).validate()
            self.assertTrue(any("expected concept" in error for error in errors))

    def test_hypothesis_experiment_reference_resolves_to_run_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            run_dir = Path(directory) / "runs" / "run-001"
            run_dir.mkdir(parents=True)
            (run_dir / "run.yaml").write_text("run_id: run-001\n", encoding="utf-8")
            store.save({"id": "hypothesis-a", "type": "hypothesis", "text": "Test",
                        "experiments": ["run-001"]})
            self.assertEqual(KnowledgeValidator(store).validate(), [])

    def test_incompatible_relation_types_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "Concept"})
            store.save({"id": "dataset-a", "type": "dataset", "name": "Dataset"})
            store.save({"id": "relation-a", "type": "relation", "source": "concept-a",
                        "target": "dataset-a", "predicate": "evaluated_on"})
            errors = KnowledgeValidator(store).validate()
            self.assertTrue(any("incompatible" in error for error in errors))

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for explicit schema migration preview and apply."""
import tempfile
import unittest
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.schema_migrator import SchemaMigrator


class TestSchemaMigrator(unittest.TestCase):
    """Ensure migrations preserve data and apply only after a complete successful plan."""

    def test_migrate_v1_to_v2_preserves_unknown_fields(self):
        migrator = SchemaMigrator()
        old = {"id": "concept-a", "type": "concept", "name": "A", "schema_version": 1,
               "created_at": "2025-01-01", "updated_at": "2025-01-01", "custom": {"x": 1}}
        preview = migrator.plan(old)
        self.assertEqual(old["schema_version"], 1)
        self.assertEqual(preview["entity"]["schema_version"], 2)
        self.assertEqual(preview["entity"]["visibility"], "shared")
        self.assertEqual(preview["entity"]["custom"], {"x": 1})

    def test_store_migration_is_preview_only_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-a", "type": "concept", "name": "A", "schema_version": 1})
            report = SchemaMigrator().migrate_store(store)
            self.assertEqual(report["migrated"][0]["entity"], "concept:concept-a")
            self.assertEqual(store.get("concept", "concept-a")["schema_version"], 1)
            applied = SchemaMigrator().migrate_store(store, dry_run=False)
            self.assertEqual(applied["applied"], ["concept:concept-a"])
            self.assertEqual(store.get("concept", "concept-a")["schema_version"], 2)

    def test_v1_paper_migration_adds_private_notes_and_empty_authors(self):
        old = {"id": "paper-old", "type": "paper", "title": "Old paper",
               "schema_version": 1, "created_at": "2025-01-01", "updated_at": "2025-01-01"}
        migrated = SchemaMigrator().migrate(old)
        self.assertEqual(migrated["authors"], [])
        self.assertIsNone(migrated["year"])
        self.assertEqual(migrated["notes_visibility"], "private")
        self.assertEqual(migrated["visibility"], "shared")

    def test_store_migration_does_not_partially_apply_if_one_record_is_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            store.save({"id": "concept-good", "type": "concept", "name": "Good", "schema_version": 1})
            store.save({"id": "concept-bad", "type": "concept", "schema_version": 1})
            report = SchemaMigrator().migrate_store(store, dry_run=False)
            self.assertTrue(report["errors"])
            self.assertEqual(store.get("concept", "concept-good")["schema_version"], 1)

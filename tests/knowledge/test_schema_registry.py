# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for typed knowledge schema validation."""
import unittest
from remgu.knowledge.schema_registry import SchemaRegistry


class TestSchemaRegistry(unittest.TestCase):
    """Check common metadata, paper-specific fields and relation predicates."""

    def setUp(self):
        self.registry = SchemaRegistry()

    def test_valid_paper_accepts_null_year(self):
        entity = {"id": "paper-a", "type": "paper", "title": "A", "authors": [],
                  "year": None, "created_at": "2026-01-01T00:00:00Z",
                  "updated_at": "2026-01-01T00:00:00Z", "schema_version": 2,
                  "visibility": "shared", "aliases": []}
        self.assertEqual(self.registry.validate_entity(entity), [])

    def test_rejects_unknown_relation_predicate(self):
        entity = {"id": "rel-a", "type": "relation", "source": "a", "target": "b",
                  "predicate": "invented", "created_at": "2026-01-01",
                  "updated_at": "2026-01-01", "schema_version": 2}
        self.assertTrue(any("unsupported predicate" in item for item in self.registry.validate_entity(entity)))

    def test_rejects_future_schema_version(self):
        entity = {"id": "concept-a", "type": "concept", "name": "A",
                  "created_at": "2026-01-01", "updated_at": "2026-01-01", "schema_version": 999}
        self.assertTrue(any("future schema_version" in item for item in self.registry.validate_entity(entity)))

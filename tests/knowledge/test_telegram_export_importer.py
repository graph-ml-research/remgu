# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for proposal-only Telegram Desktop JSON import."""
import json
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.telegram_export_importer import TelegramExportImporter


class TestTelegramExportImporter(unittest.TestCase):
    """Ensure imported messages remain private proposals until human acceptance."""

    def test_messages_become_private_comment_proposals(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory) / "research")
            source = Path(directory) / "result.json"
            source.write_text(json.dumps({
                "name": "Research group",
                "messages": [
                    {"id": 12, "date": "2026-01-01", "text": "Interesting paper https://example.org/paper"},
                    {"id": 13, "text": [{"type": "plain", "text": "A possible idea"}]},
                    {"id": 14, "text": ""},
                ],
            }), encoding="utf-8")
            proposal_ids = TelegramExportImporter(store).import_json(source)
            self.assertEqual(len(proposal_ids), 2)
            self.assertEqual(TelegramExportImporter(store).import_json(source), [])
            self.assertEqual(len(store.list("comment")), 0)
            proposal = store.get("proposal", proposal_ids[0])
            entity = proposal["payload"]["entities"][0]
            self.assertEqual(entity["type"], "comment")
            self.assertEqual(entity["visibility"], "private")
            self.assertEqual(entity["source"]["links"], ["https://example.org/paper"])

    def test_messages_without_ids_remain_distinct_and_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(directory)
            source = Path(directory) / "no-ids.json"
            source.write_text(json.dumps({"messages": [
                {"text": "first"}, {"text": "second"}
            ]}), encoding="utf-8")
            importer = TelegramExportImporter(store)
            first = importer.import_json(source)
            self.assertEqual(len(first), 2)
            self.assertEqual(importer.import_json(source), [])

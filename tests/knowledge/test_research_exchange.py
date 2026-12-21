# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for safe Research Exchange bundles."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge import KnowledgeStore, ResearchExchange


class TestResearchExchange(unittest.TestCase):
    """Verify visibility filtering, integrity checks and idempotent imports."""

    def test_round_trip_and_private_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            source = KnowledgeStore(Path(directory) / "source")
            source.save({"id": "idea-shared", "type": "idea", "text": "Shared", "visibility": "shared"})
            source.save({"id": "idea-private", "type": "idea", "text": "Private", "visibility": "private"})
            bundle = ResearchExchange(source).export(Path(directory) / "exchange.zip")
            target = KnowledgeStore(Path(directory) / "target")
            exchange = ResearchExchange(target)
            self.assertEqual(len(exchange.import_bundle(bundle, dry_run=True)["created"]), 1)
            exchange.import_bundle(bundle)
            self.assertIsNotNone(target.get("idea", "idea-shared"))
            self.assertIsNone(target.get("idea", "idea-private"))
            self.assertEqual(exchange.import_bundle(bundle)["created"], [])

    def test_targeted_visibility_policy(self):
        import zipfile, yaml
        with tempfile.TemporaryDirectory() as directory:
            store = KnowledgeStore(Path(directory) / "source")
            store.save({"id": "idea-private", "type": "idea", "text": "secret", "visibility": "private"})
            store.save({"id": "idea-shared-other", "type": "idea", "text": "other", "visibility": "shared", "applies_to": {"people": ["person-b"]}})
            store.save({"id": "idea-shared-target", "type": "idea", "text": "target", "visibility": "shared", "applies_to": {"people": ["person-a"]}})
            store.save({"id": "idea-public", "type": "idea", "text": "public", "visibility": "public"})
            bundle = ResearchExchange(store).export(Path(directory) / "targeted.zip", person="person-a")
            with zipfile.ZipFile(bundle) as archive:
                manifest = yaml.safe_load(archive.read("manifest.yaml"))
                included = set(manifest["files"])
            self.assertIn("knowledge/idea/idea-shared-target.yaml", included)
            self.assertIn("knowledge/idea/idea-public.yaml", included)
            self.assertNotIn("knowledge/idea/idea-private.yaml", included)
            self.assertNotIn("knowledge/idea/idea-shared-other.yaml", included)

    def test_imports_non_conflicting_experiment_run(self):
        import io, zipfile
        from remgu.knowledge import KnowledgeStore, ResearchExchange
        with tempfile.TemporaryDirectory() as directory:
            source = KnowledgeStore(Path(directory) / "source")
            nested_buffer = io.BytesIO()
            with zipfile.ZipFile(nested_buffer, "w") as nested:
                nested.writestr("research-archive/runs/run-007/run.yaml", "research: {}\nexecution: {}\nreview: {}\n")
            bundle = ResearchExchange(source).export(Path(directory) / "exchange.zip", experiment_archive=self._write_temp_archive(Path(directory), nested_buffer.getvalue()))
            target = KnowledgeStore(Path(directory) / "target")
            ResearchExchange(target).import_bundle(bundle)
            self.assertTrue((Path(directory) / "target" / "runs" / "run-007" / "run.yaml").is_file())

    @staticmethod
    def _write_temp_archive(directory, content):
        """Write a temporary experiment archive for exchange tests."""
        path = directory / "nested.zip"
        path.write_bytes(content)
        return path


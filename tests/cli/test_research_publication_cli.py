"""Tests for the ResearchCli command interface."""

from __future__ import annotations

import contextlib

import io

import importlib

import sys

import tempfile

import unittest

from pathlib import Path

from typing import Any

import yaml

from remgu.research_cli import main

from remgu import Experiment

from remgu.models import Motivation


class TestResearchPublicationCli(unittest.TestCase):
    """Verify snapshot and archive CLI publication commands."""

    def setUp(self) -> None:
        """Create an isolated CLI research store."""
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.base = Path(self._temporary_directory.name) / ".research"

    def tearDown(self) -> None:
        """Remove the isolated research store."""
        self._temporary_directory.cleanup()

    def run_cli(self, *args: str) -> tuple[int, str]:
        """Run the CLI and capture standard output.

        Args:
            args: Command-line arguments following the executable name.
        """
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = main(("--base-path", str(self.base), *args))
        return code, output.getvalue()

    def test_update_is_read_only_on_empty_project(self) -> None:
        """Build an empty snapshot without creating research files."""
        code, output = self.run_cli("update")
        self.assertEqual(code, 0)
        self.assertIn("Research updated.", output)
        self.assertIn("Runs: 0", output)
        self.assertFalse(self.base.exists())

    def test_archive_cli_creates_requested_output(self) -> None:
        """Create a ZIP archive at the requested destination."""
        code, output = self.run_cli("archive", "--output", str(Path(self._temporary_directory.name) / "out.zip"))
        self.assertEqual(code, 0)
        self.assertTrue(Path(output.strip()).exists())

    def test_site_cli_can_enrich_examples_with_importable_provider(self) -> None:
        """Load an application provider only when description enrichment is requested."""
        experiment = Experiment("graph-mamba", self.base)
        with experiment.run("H1", Motivation(type="new")) as run:
            run.collect({"example_id": "node-42", "score": 0.91})

        provider_dir = Path(self._temporary_directory.name) / "provider"
        provider_dir.mkdir()
        (provider_dir / "fixture_provider.py").write_text(
            """class Provider:
    def get(self, example_id): return {"id": example_id}
    def describe(self, example_id): return f"Fixture description for {example_id}"
""",
            encoding="utf-8",
        )
        sys.path.insert(0, str(provider_dir))
        importlib.invalidate_caches()
        try:
            output = Path(self._temporary_directory.name) / "site"
            code, _ = self.run_cli(
                "export", "site", "--output", str(output),
                "--example-provider", "fixture_provider:Provider",
            )
        finally:
            sys.path.remove(str(provider_dir))
            sys.modules.pop("fixture_provider", None)
            importlib.invalidate_caches()
        self.assertEqual(code, 0)
        page = (output / "examples" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Fixture description for node-42", page)

    def test_export_requires_provider_by_default(self) -> None:
        """Require an application provider unless descriptions are explicitly disabled."""
        with self.assertRaisesRegex(SystemExit, "Example descriptions are enabled by default"):
            self.run_cli("export", "markdown", "--output", str(Path(self._temporary_directory.name) / "research.md"))

    def test_export_markdown_cli_creates_requested_output(self) -> None:
        """Export the empty snapshot as a standalone Markdown document."""
        destination = Path(self._temporary_directory.name) / "research.md"
        code, output = self.run_cli("export", "markdown", "--no-describe-examples", "--output", str(destination))
        self.assertEqual(code, 0)
        self.assertEqual(Path(output.strip()), destination)
        content = destination.read_text(encoding="utf-8")
        self.assertIn("# Research report", content)
        self.assertIn("Total runs: 0", content)
        self.assertFalse(self.base.exists())

    def test_export_markdown_cli_refuses_to_overwrite(self) -> None:
        """Preserve an existing report instead of overwriting it implicitly."""
        destination = Path(self._temporary_directory.name) / "research.md"
        destination.write_text("keep me", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "already exists"):
            self.run_cli("export", "markdown", "--no-describe-examples", "--output", str(destination))
        self.assertEqual(destination.read_text(encoding="utf-8"), "keep me")

    def test_export_site_cli_creates_static_site(self) -> None:
        """Export an empty snapshot to the requested static site directory."""
        destination = Path(self._temporary_directory.name) / "site"
        code, output = self.run_cli("export", "site", "--no-describe-examples", "--output", str(destination))
        self.assertEqual(code, 0)
        self.assertEqual(Path(output.strip()), destination)
        self.assertTrue((destination / "index.html").is_file())
        self.assertTrue((destination / "style.css").is_file())
        self.assertTrue((destination / "examples" / "index.html").is_file())
        self.assertFalse(self.base.exists())

    def test_export_site_refuses_output_inside_research_store(self) -> None:
        """Keep generated publication artifacts outside the source-of-truth tree."""
        destination = self.base / "site"
        with self.assertRaisesRegex(SystemExit, "outside the research data directory"):
            self.run_cli("export", "site", "--no-describe-examples", "--output", str(destination))
        self.assertFalse(self.base.exists())

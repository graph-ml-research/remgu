# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""CLI integration tests for research knowledge commands."""
import tempfile
import unittest
from pathlib import Path
from remgu.research_cli import ResearchCli


class TestKnowledgeCli(unittest.TestCase):
    """Exercise core CLI flows without network services."""

    def test_paper_import_check_and_exchange(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "papers.csv"
            csv_path.write_text("title,authors,year,url\nPaper,A;B,2025,https://example.test/p\n", encoding="utf-8")
            base = root / ".research"
            cli = ResearchCli()
            self.assertEqual(cli.main(["--base-path", str(base), "papers", "import", str(csv_path)]), 0)
            self.assertEqual(cli.main(["--base-path", str(base), "knowledge", "check"]), 0)
            bundle = root / "exchange.zip"
            self.assertEqual(cli.main(["--base-path", str(base), "exchange", "export", "--output", str(bundle)]), 0)
            self.assertEqual(cli.main(["--base-path", str(root / "target"), "exchange", "import", str(bundle), "--dry-run"]), 0)

    def test_nested_ideas_and_hypothesis_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            cli = ResearchCli()
            base = str(Path(directory) / ".research")
            self.assertEqual(cli.main(["--base-path", base, "ideas", "create", "--text", "Test idea"]), 0)
            self.assertEqual(cli.main(["--base-path", base, "hypothesis", "create", "--from", "idea-001", "--text", "Test hypothesis"]), 0)

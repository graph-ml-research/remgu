import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from remgu.research_cli import main


class TestResearchDiscoveryAdd(unittest.TestCase):
    def test_add_paper_accepts_arxiv_without_manual_title(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / ".research"
            resolved = {"title": "Resolved title", "authors": ["A. Author"], "year": 2025,
                        "doi": None, "url": "https://arxiv.org/abs/2501.00663", "text": "Abstract",
                        "abstract": "Abstract", "journal": None, "source_ids": {"arxiv": "2501.00663"},
                        "representation_type": "url", "fetch_error": None}
            output = io.StringIO()
            with patch("remgu.research_cli.PaperMetadataResolver") as resolver:
                resolver.return_value.resolve.return_value = resolved
                with contextlib.redirect_stdout(output):
                    code = main(("--base-path", str(base), "discovery", "add", "paper", "--arxiv", "2501.00663"))
            self.assertEqual(code, 0)
            material_id = output.getvalue().strip()
            item = yaml.safe_load((base / "discovery" / "materials" / f"{material_id}.yaml").read_text(encoding="utf-8"))
            self.assertEqual(item["title"], "Resolved title")
            self.assertEqual(item["source_ids"]["arxiv"], "2501.00663")
            self.assertEqual(item["url"], "https://arxiv.org/abs/2501.00663")

    def test_non_paper_still_requires_title(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(SystemExit, "--title is required"):
                main(("--base-path", directory, "discovery", "add", "note"))

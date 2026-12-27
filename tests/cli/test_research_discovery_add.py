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
            progress = io.StringIO()
            with patch("remgu.research_cli.PaperMetadataResolver") as resolver:
                resolver.return_value.resolve.return_value = resolved
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(progress):
                    code = main(("--base-path", str(base), "discovery", "add", "paper", "--arxiv", "2501.00663"))
            self.assertEqual(code, 0)
            self.assertIn("[5/5] Saving the paper record", progress.getvalue())
            self.assertIn("DOI: not found", progress.getvalue())
            material_id = output.getvalue().strip()
            item = yaml.safe_load((base / "discovery" / "materials" / f"{material_id}.yaml").read_text(encoding="utf-8"))
            self.assertEqual(item["title"], "Resolved title")
            self.assertEqual(item["source_ids"]["arxiv"], "2501.00663")
            self.assertEqual(item["url"], "https://arxiv.org/abs/2501.00663")


    def test_short_add_accepts_arxiv_html_url_without_provider_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / ".research"
            resolved = {"title": "Resolved title", "authors": ["A. Author"], "year": 2025,
                        "doi": None, "url": "https://arxiv.org/abs/2501.00663", "text": "Full text",
                        "abstract": "Abstract", "journal": None, "source_ids": {"arxiv": "2501.00663"},
                        "source_type": "arxiv", "representation_type": "html", "fetch_error": None}
            output = io.StringIO()
            with patch("remgu.research_cli.PaperMetadataResolver") as resolver:
                resolver.return_value.resolve.return_value = resolved
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                    code = main(("--base-path", str(base), "add", "https://arxiv.org/html/2501.00663"))
            self.assertEqual(code, 0)
            resolver.return_value.resolve.assert_called_once()
            self.assertTrue(callable(resolver.return_value.resolve.call_args.kwargs["progress"]))
            material_id = output.getvalue().strip()
            item = yaml.safe_load((base / "discovery" / "materials" / f"{material_id}.yaml").read_text(encoding="utf-8"))
            self.assertEqual(item["title"], "Resolved title")
            self.assertEqual(item["provenance"]["detected_source_type"], "arxiv")

    def test_short_add_accepts_paper_then_positional_pdf_url(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / ".research"
            resolved = {"title": "Resolved title", "authors": [], "year": 2025,
                        "doi": None, "url": "https://arxiv.org/abs/2501.00663", "text": "Full text",
                        "abstract": None, "journal": None, "source_ids": {"arxiv": "2501.00663"},
                        "source_type": "arxiv", "representation_type": "html", "fetch_error": None}
            with patch("remgu.research_cli.PaperMetadataResolver") as resolver:
                resolver.return_value.resolve.return_value = resolved
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = main(("--base-path", str(base), "add", "paper", "https://arxiv.org/pdf/2501.00663"))
            self.assertEqual(code, 0)
            resolver.return_value.resolve.assert_called_once()
            self.assertTrue(callable(resolver.return_value.resolve.call_args.kwargs["progress"]))

    def test_legacy_discovery_add_accepts_positional_source_url(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / ".research"
            resolved = {"title": "Resolved title", "authors": [], "year": 2025,
                        "doi": None, "url": "https://arxiv.org/abs/2501.00663", "text": "Full text",
                        "abstract": None, "journal": None, "source_ids": {"arxiv": "2501.00663"},
                        "source_type": "arxiv", "representation_type": "html", "fetch_error": None}
            with patch("remgu.research_cli.PaperMetadataResolver") as resolver:
                resolver.return_value.resolve.return_value = resolved
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = main(("--base-path", str(base), "discovery", "add", "paper",
                                 "https://arxiv.org/html/2501.00663"))
            self.assertEqual(code, 0)
            resolver.return_value.resolve.assert_called_once()
            self.assertTrue(callable(resolver.return_value.resolve.call_args.kwargs["progress"]))


    def test_short_add_rejects_unknown_url_with_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(SystemExit, "Cannot identify publication source"):
                    main(("--base-path", directory, "add", "https://unknown.example/random/path"))

    def test_non_paper_still_requires_title(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(SystemExit, "--title is required"):
                main(("--base-path", directory, "discovery", "add", "note"))

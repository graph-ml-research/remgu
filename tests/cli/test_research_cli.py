"""Tests for the ResearchCli command interface."""

from __future__ import annotations
import contextlib
import io
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from typing import Any
import yaml

from remgu.research_cli import main
from remgu.knowledge.llm_request_queue import LLMRequestQueue


class TestResearchCli(unittest.TestCase):
    """Verify command-line lifecycle operations and output."""

    def setUp(self) -> None:
        """Create an isolated CLI storage directory."""
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.base = Path(self._temporary_directory.name) / ".research"

    def tearDown(self) -> None:
        """Remove the isolated CLI storage directory."""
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

    def read_run(self, run_id: str = "run-001") -> dict[str, Any]:
        """Load persisted run metadata.

        Args:
            run_id: Identifier of the run to load.
        """
        return yaml.safe_load((self.base / "runs" / run_id / "run.yaml").read_text(encoding="utf-8"))


    def test_llm_configure_reuses_saved_key_without_prompting(self):
        with patch.dict("os.environ", {}, clear=False), \
             patch("getpass.getpass", side_effect=AssertionError("must not prompt")), \
             patch("remgu.knowledge.llm_config_store.LLMConfigStore.get_environment_key", return_value=None), \
             patch("remgu.knowledge.llm_config_store.LLMConfigStore.get_environment_key_name", return_value=None), \
             patch("remgu.knowledge.llm_config_store.LLMConfigStore.get_stored_key", return_value="saved-secret"):
            code, output = self.run_cli(
                "llm", "configure", "--provider", "deepseek", "--provider-type", "deepseek",
                "--model", "deepseek-chat", "--base-url", "https://api.deepseek.com",
            )
        self.assertEqual(code, 0)
        self.assertIn("already stored", output)

    def test_llm_configure_uses_deepseek_environment_key_without_prompting(self):
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "environment-secret"}), \
             patch("getpass.getpass", side_effect=AssertionError("must not prompt")), \
             patch("remgu.knowledge.llm_config_store.LLMConfigStore.get_stored_key", return_value=None):
            code, output = self.run_cli(
                "llm", "configure", "--provider", "deepseek", "--provider-type", "deepseek",
                "--model", "deepseek-chat", "--base-url", "https://api.deepseek.com",
            )
        self.assertEqual(code, 0)
        self.assertIn("DEEPSEEK_API_KEY", output)
        self.assertIn("not copied to a file", output)
        config_text = (self.base / "llm.yaml").read_text(encoding="utf-8")
        self.assertNotIn("environment-secret", config_text)

    def test_new_creates_running_execution_and_pending_review(self) -> None:
        """Create a running run with an unreviewed state."""
        code, _ = self.run_cli("new", "--hypothesis", "H1", "--motivation-type", "new")
        self.assertEqual(code, 0)
        data = self.read_run()
        self.assertEqual(data["execution"]["status"], "running")
        self.assertEqual(data["review"]["status"], "needs_review")
        self.assertEqual((self.base / "active").read_text().strip(), "run-001")

    def test_new_forbids_second_active_run(self) -> None:
        """Reject creation while another run remains active."""
        self.run_cli("new", "--hypothesis", "H1")
        with self.assertRaisesRegex(SystemExit, "already active"):
            self.run_cli("new", "--hypothesis", "H2")

    def test_resume_restores_missing_active_pointer_without_changing_state(self) -> None:
        """Restore a missing active pointer for a still-running run."""
        self.run_cli("new", "--hypothesis", "H1")
        (self.base / "active").unlink()
        code, _ = self.run_cli("resume", "run-001")
        self.assertEqual(code, 0)
        data = self.read_run()
        self.assertEqual(data["execution"]["status"], "running")
        self.assertEqual(data["review"]["status"], "needs_review")
        self.assertEqual((self.base / "active").read_text().strip(), "run-001")

    def test_resume_rejects_terminal_run(self) -> None:
        """Reject resuming a terminal execution."""
        self.run_cli("new", "--hypothesis", "H1")
        (self.base / "active").unlink()
        data = self.read_run()
        data["execution"]["status"] = "completed"
        data["execution"]["finished_at"] = "2026-09-25T10:00:00Z"
        (self.base / "runs" / "run-001" / "run.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "Only a running run"):
            self.run_cli("resume", "run-001")

    def test_finish_moves_review_to_reviewed(self) -> None:
        """Attach conclusion and next step to a completed run."""
        self.run_cli("new", "--hypothesis", "H1")
        data = self.read_run()
        data["execution"]["status"] = "completed"
        data["execution"]["finished_at"] = "2026-09-25T10:00:00Z"
        (self.base / "runs" / "run-001" / "run.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        (self.base / "active").unlink()
        code, _ = self.run_cli("finish", "run-001", "--conclusion", "H1 supported", "--next-step", "Run H2")
        self.assertEqual(code, 0)
        self.assertEqual(self.read_run()["review"], {"status": "reviewed", "conclusion": "H1 supported", "next_step": "Run H2"})

    def test_finish_requires_completed_execution(self) -> None:
        """Reject review before execution is complete."""
        self.run_cli("new", "--hypothesis", "H1")
        with self.assertRaisesRegex(SystemExit, "completed execution"):
            self.run_cli("finish", "run-001", "--conclusion", "x", "--next-step", "y")

    def test_finish_requires_both_review_fields(self) -> None:
        """Require both conclusion and next step for review."""
        self.run_cli("new", "--hypothesis", "H1")
        data = self.read_run()
        data["execution"]["status"] = "completed"
        data["execution"]["finished_at"] = "2026-09-25T10:00:00Z"
        (self.base / "runs" / "run-001" / "run.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        (self.base / "active").unlink()
        with self.assertRaisesRegex(SystemExit, "--conclusion is required"):
            self.run_cli("finish", "run-001", "--next-step", "y")
        with self.assertRaisesRegex(SystemExit, "--next-step is required"):
            self.run_cli("finish", "run-001", "--conclusion", "x")

    def test_status_reports_both_lifecycles(self) -> None:
        """Print execution and review states for the active run."""
        self.run_cli("new", "--hypothesis", "H1")
        code, output = self.run_cli("status")
        self.assertEqual(code, 0)
        self.assertIn("execution.status: running", output)
        self.assertIn("review.status: needs_review", output)

    def test_previous_lists_recent_runs_oldest_first(self) -> None:
        """List recent runs in ascending run-id order."""
        self.run_cli("new", "--hypothesis", "First hypothesis", "--motivation-type", "new")
        (self.base / "active").unlink()
        self.run_cli("new", "--hypothesis", "Second hypothesis", "--motivation-type", "previous_run", "--reference", "run-001")
        (self.base / "active").unlink()
        _, output = self.run_cli("previous")
        lines = [line for line in output.splitlines() if line]
        self.assertTrue(lines[0].startswith("run-001 | execution=running | review=needs_review"))
        self.assertTrue(lines[1].startswith("run-002 | execution=running | review=needs_review"))
        self.assertIn("motivation=previous_run -> run-001", lines[1])
        self.assertIn("hypothesis=Second hypothesis", lines[1])

    def test_previous_limit_returns_only_requested_number(self) -> None:
        """Limit the number of runs displayed by the previous command."""
        for index in range(3):
            self.run_cli("new", "--hypothesis", f"H{index + 1}")
            (self.base / "active").unlink()
        _, output = self.run_cli("previous", "--limit", "2")
        lines = [line for line in output.splitlines() if line]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("run-002 |"))
        self.assertTrue(lines[1].startswith("run-003 |"))

    def test_previous_when_no_runs(self) -> None:
        """Report an empty research store clearly."""
        _, output = self.run_cli("previous")
        self.assertEqual(output.strip(), "runs: none")

    def test_match_saves_candidates_without_changing_canonical_concepts(self):
        from remgu import KnowledgeStore
        store = KnowledgeStore(self.base)
        store.save({"id": "graph-learning", "type": "concept", "name": "Graph learning"})
        store.save({"id": "proposal-001", "type": "proposal", "payload": {"entities": [
            {"id": "candidate-graph", "type": "concept", "name": "Graph learning"},
        ]}})
        code, output = self.run_cli("match", "proposal-001")
        self.assertEqual(code, 0)
        self.assertIn("graph-learning", output)
        self.assertIn("Ontology unchanged", output)
        self.assertEqual(len(store.list("concept")), 1)
        proposal = store.get("proposal", "proposal-001")
        self.assertEqual(proposal["match_status"], "pending_review")
        self.assertEqual(proposal["match_candidates"]["candidate-graph"][0]["candidate_id"], "graph-learning")

    def test_match_can_limit_candidates_to_one_extracted_concept(self):
        from remgu import KnowledgeStore
        store = KnowledgeStore(self.base)
        store.save({"id": "graph-learning", "type": "concept", "name": "Graph learning"})
        store.save({"id": "proposal-001", "type": "proposal", "payload": {"entities": [
            {"id": "candidate-graph", "type": "concept", "name": "Graph learning"},
            {"id": "candidate-memory", "type": "concept", "name": "Memory"},
        ]}})
        code, _ = self.run_cli("match", "proposal-001", "--concept", "candidate-graph")
        self.assertEqual(code, 0)
        proposal = store.get("proposal", "proposal-001")
        self.assertEqual(list(proposal["match_candidates"]), ["candidate-graph"])

    def test_show_starts_local_ui_without_opening_browser_when_requested(self):
        with patch("remgu.research_cli.ResearchUIServer.serve") as serve:
            code, _ = self.run_cli("show", "--no-browser", "--port", "8765")
        self.assertEqual(code, 0)
        serve.assert_called_once_with(None, open_browser=False)

    def test_literature_ranks_related_local_papers(self):
        from remgu import KnowledgeStore
        store = KnowledgeStore(self.base)
        store.save({"id": "paper-a", "type": "paper", "title": "Reference", "topic": ["graphs"]})
        store.save({"id": "paper-b", "type": "paper", "title": "Related", "topic": ["graphs"]})
        store.save({"id": "concept-a", "type": "concept", "paper_id": "paper-a"})
        store.save({"id": "concept-b", "type": "concept", "paper_id": "paper-b"})
        code, output = self.run_cli("literature", "paper-a")
        self.assertEqual(code, 0)
        self.assertIn("paper-b", output)
        self.assertIn("formula_version", output)


    def test_llm_usage_reports_recorded_tokens_and_unknown_cost(self) -> None:
        """Summarize actual queue usage without treating unknown cost as zero."""
        queue = LLMRequestQueue(self.base)
        priced = queue.enqueue("local", "model", "extract", {"prompt": "x"})
        queue.update_status(
            priced, "completed", usage={"prompt_tokens": 12, "completion_tokens": 8},
            cost=0.0004, cost_currency="USD", cost_unknown=False,
        )
        unpriced = queue.enqueue("local", "model", "extract", {"prompt": "y"})
        queue.update_status(
            unpriced, "completed", usage={"prompt_tokens": 5, "completion_tokens": 3},
            cost_unknown=True,
        )
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date().isoformat()
        code, output = self.run_cli("llm", "usage", "--since", today, "--until", today)
        self.assertEqual(code, 0)
        self.assertIn("completed requests: 2", output)
        self.assertIn("input tokens: 17", output)
        self.assertIn("output tokens: 11", output)
        self.assertIn("0.000400 USD", output)
        self.assertIn("requests with unknown cost: 1", output)

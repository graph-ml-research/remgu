# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Command-line interface for ReMgu research lifecycle operations."""
from __future__ import annotations

import argparse
import importlib
from datetime import datetime
from pathlib import Path
from typing import Sequence

from remgu.consistency.consistency_report import ConsistencyReport
from remgu.models.execution import Execution
from remgu.models.motivation import Motivation
from remgu.consistency.research_checker import ResearchChecker
from remgu.models.research_metadata import ResearchMetadata
from remgu.models.review import Review
from remgu.run import Run
from remgu.file_storage import FileStorage
from remgu.research_snapshot import ResearchSnapshotBuilder
from remgu.publication import ArchiveAdapter, MarkdownAdapter, StaticSiteAdapter
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_validator import KnowledgeValidator
from remgu.knowledge.paper_csv_importer import PaperCsvImporter
from remgu.knowledge.proposal_manager import ProposalManager
from remgu.knowledge.knowledge_search import KnowledgeSearch
from remgu.knowledge.research_exchange import ResearchExchange
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue


class ResearchCli:
    """Own the argument parser and command handlers for the ``research`` CLI."""

    def __init__(self) -> None:
        """Create the CLI parser and register all supported commands."""
        self.parser = self._build_parser()
        """Argument parser used by the CLI entry point."""

    def main(self, argv: Sequence[str] | None = None) -> int:
        """Parse arguments and execute the selected command.

        Args:
            argv: Optional command-line arguments without the executable name.
        """
        args = self.parser.parse_args(argv)
        return args.func(args)

    def _build_parser(self) -> argparse.ArgumentParser:
        """Construct the complete ``research`` command parser."""
        parser = argparse.ArgumentParser(prog="research")
        parser.add_argument("--base-path", default=".research")
        subparsers = parser.add_subparsers(dest="command", required=True)
        new = subparsers.add_parser("new")
        new.add_argument("--hypothesis", required=True)
        new.add_argument("--motivation-type", default="new")
        new.add_argument("--reference")
        new.set_defaults(func=self._cmd_new)
        finish = subparsers.add_parser("finish")
        finish.add_argument("run_id", nargs="?")
        finish.add_argument("--conclusion")
        finish.add_argument("--next-step")
        finish.set_defaults(func=self._cmd_finish)
        resume = subparsers.add_parser("resume")
        resume.add_argument("run_id", nargs="?")
        resume.set_defaults(func=self._cmd_resume)
        status = subparsers.add_parser("status")
        status.set_defaults(func=self._cmd_status)
        check = subparsers.add_parser("check")
        check.set_defaults(func=self._cmd_check)
        update = subparsers.add_parser("update")
        update.set_defaults(func=self._cmd_update)
        archive = subparsers.add_parser("archive")
        archive.add_argument("--output", default="research-archive.zip")
        archive.add_argument("--person")
        archive.add_argument("--project")
        archive.add_argument("--paper")
        archive.add_argument("--recipient")
        archive.add_argument("--include-private", action="store_true")
        archive.set_defaults(func=self._cmd_archive)
        export = subparsers.add_parser("export")
        export_subparsers = export.add_subparsers(dest="export_format", required=True)
        markdown = export_subparsers.add_parser("markdown")
        markdown.add_argument("--output", default="research.md")
        markdown.add_argument("--describe-examples", dest="describe_examples", action="store_true",
                              help="Enable short descriptions via an ExampleProvider (default)")
        markdown.add_argument("--no-describe-examples", dest="describe_examples", action="store_false",
                              help="Disable example descriptions for this export")
        markdown.set_defaults(describe_examples=True)
        markdown.add_argument("--example-provider", help="Import path module:Class for an ExampleProvider")
        markdown.set_defaults(func=self._cmd_export_markdown)
        site = export_subparsers.add_parser("site")
        site.add_argument("--output", default="site")
        site.add_argument("--describe-examples", dest="describe_examples", action="store_true",
                          help="Enable short descriptions via an ExampleProvider (default)")
        site.add_argument("--no-describe-examples", dest="describe_examples", action="store_false",
                          help="Disable example descriptions for this export")
        site.set_defaults(describe_examples=True)
        site.add_argument("--example-provider", help="Import path module:Class for an ExampleProvider")
        site.set_defaults(func=self._cmd_export_site)
        simulation = subparsers.add_parser("simulation", help="Run and inspect controlled simulations")
        simulation_subparsers = simulation.add_subparsers(dest="simulation_command", required=True)
        simulation_run = simulation_subparsers.add_parser("run", help="Run a reproducible graph simulation")
        simulation_run.add_argument("--output", default="simulation-result.json")
        simulation_run.add_argument("--seed", type=int, default=0)
        simulation_run.add_argument("--nodes-per-community", type=int, default=5)
        simulation_run.add_argument("--edge-probability", type=float, default=0.6)
        simulation_run.add_argument("--remove-bridge", action="store_true")
        simulation_run.set_defaults(func=self._cmd_simulation_run)
        simulation_report = simulation_subparsers.add_parser("report", help="Create an offline HTML report")
        simulation_report.add_argument("input", help="Simulation result JSON")
        simulation_report.add_argument("--output", default="simulation-report.html")
        simulation_report.set_defaults(func=self._cmd_simulation_report)
        simulation_dashboard = simulation_subparsers.add_parser("dashboard", help="Serve a local live dashboard")
        simulation_dashboard.add_argument("input", help="Simulation result JSON")
        simulation_dashboard.add_argument("--port", type=int, default=8765)
        simulation_dashboard.set_defaults(func=self._cmd_simulation_dashboard)
        knowledge = subparsers.add_parser("knowledge", help="Manage research knowledge")
        knowledge_sub = knowledge.add_subparsers(dest="knowledge_command", required=True)
        create = knowledge_sub.add_parser("add", help="Add a typed knowledge entity from YAML")
        create.add_argument("input")
        create.set_defaults(func=self._cmd_knowledge_add)
        validate = knowledge_sub.add_parser("check", help="Validate knowledge records and references")
        validate.set_defaults(func=self._cmd_knowledge_check)
        papers = subparsers.add_parser("papers", help="Manage scientific papers")
        papers_sub = papers.add_subparsers(dest="papers_command", required=True)
        papers_import = papers_sub.add_parser("import")
        papers_import.add_argument("input")
        papers_import.add_argument("--mapping", help="YAML mapping of canonical fields to CSV headers")
        papers_import.set_defaults(func=self._cmd_papers_import)
        ideas = subparsers.add_parser("ideas", help="Manage research ideas")
        ideas_sub = ideas.add_subparsers(dest="ideas_command", required=True)
        ideas_list = ideas_sub.add_parser("list")
        ideas_list.add_argument("--person")
        ideas_list.add_argument("--project")
        ideas_list.add_argument("--related-to")
        ideas_list.set_defaults(func=self._cmd_ideas_list)
        ideas_create = ideas_sub.add_parser("create", help="Create a research idea")
        ideas_create.add_argument("--text", required=True)
        ideas_create.add_argument("--visibility", choices=("private", "shared", "public"), default="private")
        ideas_create.add_argument("--author")
        ideas_create.add_argument("--person", action="append", default=[])
        ideas_create.add_argument("--project", action="append", default=[])
        ideas_create.set_defaults(func=self._cmd_idea_create)
        hypothesis = subparsers.add_parser("hypothesis", help="Manage research hypotheses")
        hypothesis_sub = hypothesis.add_subparsers(dest="hypothesis_command", required=True)
        hypothesis_create = hypothesis_sub.add_parser("create")
        hypothesis_create.add_argument("--from", dest="idea_id", required=True)
        hypothesis_create.add_argument("--text", required=True)
        hypothesis_create.add_argument("--project")
        hypothesis_create.add_argument("--visibility", choices=("private", "shared", "public"), default="private")
        hypothesis_create.set_defaults(func=self._cmd_hypothesis_create)
        search = subparsers.add_parser("search", help="Search research knowledge")
        search.add_argument("query")
        search.add_argument("--limit", type=int, default=20)
        search.set_defaults(func=self._cmd_knowledge_search)
        context = subparsers.add_parser("context", help="Retrieve compact ontology context")
        context.add_argument("query")
        context.add_argument("--limit", type=int, default=30)
        context.set_defaults(func=self._cmd_knowledge_context)
        proposal = subparsers.add_parser("proposal", help="Review LLM and exchange proposals")
        proposal_sub = proposal.add_subparsers(dest="proposal_command", required=True)
        proposal_list = proposal_sub.add_parser("list")
        proposal_list.set_defaults(func=self._cmd_proposal_list)
        proposal_show = proposal_sub.add_parser("show")
        proposal_show.add_argument("proposal_id")
        proposal_show.set_defaults(func=self._cmd_proposal_show)
        proposal_edit = proposal_sub.add_parser("edit")
        proposal_edit.add_argument("proposal_id")
        proposal_edit.add_argument("input", help="YAML entity payload")
        proposal_edit.set_defaults(func=self._cmd_proposal_edit)
        for action in ("accept", "reject"):
            proposal_action = proposal_sub.add_parser(action)
            proposal_action.add_argument("proposal_id")
            if action == "accept":
                proposal_action.add_argument("--replace", action="store_true", help="Explicitly replace an existing canonical entity")
            proposal_action.set_defaults(func=self._cmd_proposal_review, decision=action)
        llm = subparsers.add_parser("llm", help="Configure providers and inspect persistent LLM requests")
        llm_sub = llm.add_subparsers(dest="llm_command", required=True)
        llm_configure = llm_sub.add_parser("configure")
        llm_configure.add_argument("--provider", required=True)
        llm_configure.add_argument("--base-url", required=True)
        llm_configure.add_argument("--model", required=True)
        llm_configure.add_argument("--provider-type", default="openai_compatible")
        llm_configure.set_defaults(func=self._cmd_llm_configure)
        for llm_action in ("status", "queue"):
            llm_item = llm_sub.add_parser(llm_action)
            llm_item.set_defaults(func=self._cmd_llm_status)
        for llm_action in ("retry", "cancel"):
            llm_item = llm_sub.add_parser(llm_action)
            llm_item.add_argument("request_id")
            llm_item.set_defaults(func=self._cmd_llm_request_action, action=llm_action)
        exchange = subparsers.add_parser("exchange", help="Exchange research knowledge and experiments")
        exchange_sub = exchange.add_subparsers(dest="exchange_command", required=True)
        exchange_export = exchange_sub.add_parser("export")
        exchange_export.add_argument("--output", default="research-exchange.zip")
        exchange_export.add_argument("--person")
        exchange_export.add_argument("--project")
        exchange_export.add_argument("--paper")
        exchange_export.add_argument("--since")
        exchange_export.add_argument("--recipient")
        exchange_export.add_argument("--include-private", action="store_true")
        exchange_export.add_argument("--experiment-archive")
        exchange_export.set_defaults(func=self._cmd_exchange_export)
        exchange_import = exchange_sub.add_parser("import")
        exchange_import.add_argument("input")
        exchange_import.add_argument("--dry-run", action="store_true")
        exchange_import.set_defaults(func=self._cmd_exchange_import)
        previous = subparsers.add_parser("previous")
        previous.add_argument("--limit", type=int, default=5)
        previous.set_defaults(func=self._cmd_previous)
        return parser

    def _storage(self, args: argparse.Namespace) -> FileStorage:
        """Create storage from parsed CLI arguments.

        Args:
            args: Parsed namespace containing ``base_path``.
        """
        return FileStorage(Path(args.base_path))

    def _load_run(self, storage: FileStorage, run_id: str) -> Run:
        """Load a persisted run for CLI operations.

        Args:
            storage: Storage service containing the run.
            run_id: Identifier of the run to load.
        """
        data = storage.read_run(run_id)
        if not data:
            raise SystemExit(f"Run not found: {run_id}")
        try:
            research_data = data["research"]
            motivation_data = research_data["motivation"]
            execution_data = data["execution"]
            review_data = data["review"]
            motivation = Motivation(type=str(motivation_data["type"]), reference=motivation_data.get("reference"))
            execution = Execution(status=str(execution_data["status"]),
                                  started_at=self._parse_time(execution_data.get("started_at")),
                                  finished_at=self._parse_time(execution_data.get("finished_at")),
                                  error=execution_data.get("error"))
            review = Review(status=str(review_data.get("status", "needs_review")),
                            conclusion=review_data.get("conclusion"), next_step=review_data.get("next_step"))
            return Run(run_id=run_id,
                       research=ResearchMetadata(hypothesis=str(research_data["hypothesis"]), motivation=motivation),
                       storage=storage, path=storage.run_path(run_id), execution=execution, review=review)
        except (KeyError, TypeError, ValueError) as exc:
            raise SystemExit(f"Invalid run.yaml for {run_id}: {exc}") from exc

    def _cmd_new(self, args: argparse.Namespace) -> int:
        """Create and activate a new research run from CLI arguments.

        Args:
            args: Parsed ``new`` command arguments.
        """
        storage = self._storage(args)
        storage.initialize()
        if storage.get_active() is not None:
            raise SystemExit(f"Another run is already active: {storage.get_active()}")
        run_id = storage.next_run_id()
        run = Run(run_id=run_id,
                  research=ResearchMetadata(hypothesis=args.hypothesis,
                                             motivation=Motivation(args.motivation_type, args.reference)),
                  storage=storage, path=storage.run_path(run_id),
                  execution=Execution(status="running"), review=Review())
        storage.set_active(run_id)
        run.start()
        print(run_id)
        return 0

    def _cmd_finish(self, args: argparse.Namespace) -> int:
        """Attach human review to a completed run.

        Args:
            args: Parsed ``finish`` command arguments.
        """
        storage = self._storage(args)
        run_id = args.run_id or storage.get_active()
        if run_id is None:
            raise SystemExit("No run specified and no active run exists")
        run = self._load_run(storage, run_id)
        if run.execution.status != "completed":
            raise SystemExit("Research review is available only after a completed execution")
        if run.review.status == "reviewed":
            raise SystemExit(f"Run is already reviewed: {run_id}")
        if not args.conclusion:
            raise SystemExit("--conclusion is required")
        if not args.next_step:
            raise SystemExit("--next-step is required")
        run.review.conclusion = args.conclusion
        run.review.next_step = args.next_step
        run.review.status = "reviewed"
        run.save()
        print(run_id)
        return 0

    def _cmd_resume(self, args: argparse.Namespace) -> int:
        """Restore an active pointer for a running run.

        Args:
            args: Parsed ``resume`` command arguments.
        """
        storage = self._storage(args)
        run_id = args.run_id or storage.get_active()
        if run_id is None:
            raise SystemExit("No run specified and no active run exists")
        run = self._load_run(storage, run_id)
        if run.execution.status != "running":
            raise SystemExit(f"Only a running run can be resumed: {run_id} ({run.execution.status})")
        active = storage.get_active()
        if active is None:
            storage.set_active(run_id)
        elif active != run_id:
            raise SystemExit(f"Another run is already active: {active}")
        print(run_id)
        return 0

    def _cmd_check(self, args: argparse.Namespace) -> int:
        """Run read-only src consistency analysis and print its report.

        Args:
            args: Parsed ``check`` command arguments.
        """
        storage = self._storage(args)
        report = ResearchChecker(storage).check()
        self._print_report(report)
        return 0

    def _cmd_update(self, args: argparse.Namespace) -> int:
        """Build a read-only research snapshot and print its summary.

        Args:
            args: Parsed ``update`` command arguments.
        """
        snapshot = ResearchSnapshotBuilder(args.base_path, describe_examples=False).build()
        print("Research updated.")
        print()
        print(f"Runs: {snapshot.summary.total_runs}")
        print(f"Completed: {snapshot.summary.completed}")
        print(f"Failed: {snapshot.summary.failed}")
        print(f"Aborted: {snapshot.summary.aborted}")
        print(f"Running: {snapshot.summary.running}")
        print()
        print(f"Reviewed: {snapshot.summary.reviewed}")
        print(f"Needs review: {snapshot.summary.needs_review}")
        warnings = sum(issue.severity != "error" for issue in snapshot.findings)
        errors = sum(issue.severity == "error" for issue in snapshot.findings)
        print()
        print(f"Findings: {warnings} warnings, {errors} errors")
        return 0

    def _cmd_archive(self, args: argparse.Namespace) -> int:
        """Build a snapshot and publish it as a self-contained ZIP archive.

        Args:
            args: Parsed ``archive`` command arguments, including ``output``.
        """
        if args.person or args.project or args.paper or args.recipient or args.include_private:
            import tempfile
            with tempfile.TemporaryDirectory() as temporary_directory:
                experiment_archive = Path(temporary_directory) / "research-archive.zip"
                snapshot = ResearchSnapshotBuilder(args.base_path, describe_examples=False).build()
                ArchiveAdapter(args.base_path).create(snapshot, experiment_archive)
                output = ResearchExchange(self._knowledge_store(args)).export(
                    args.output, person=args.person, project=args.project, paper=args.paper, recipient=args.recipient,
                    include_private=args.include_private, experiment_archive=experiment_archive)
            print(output)
            return 0
        snapshot = ResearchSnapshotBuilder(args.base_path, describe_examples=False).build()
        try:
            output = ArchiveAdapter(args.base_path).create(snapshot, args.output)
        except FileExistsError as exc:
            raise SystemExit(str(exc)) from exc
        print(output)
        return 0

    def _knowledge_store(self, args: argparse.Namespace) -> KnowledgeStore:
        """Return the knowledge store sharing the existing research root."""
        store = KnowledgeStore(args.base_path)
        store.initialize()
        return store

    def _cmd_knowledge_add(self, args: argparse.Namespace) -> int:
        """Add one typed entity from a YAML document."""
        import yaml
        data = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise SystemExit("Knowledge input must be a YAML mapping")
        print(self._knowledge_store(args).save(data))
        return 0

    def _cmd_knowledge_check(self, args: argparse.Namespace) -> int:
        """Validate the canonical knowledge graph."""
        errors = KnowledgeValidator(self._knowledge_store(args)).validate()
        if errors:
            for error in errors:
                print(f"ERROR: {error}")
            return 1
        print("Knowledge validation: OK")
        return 0

    def _cmd_papers_import(self, args: argparse.Namespace) -> int:
        """Import paper metadata from CSV without changing the source file."""
        import yaml
        mapping = yaml.safe_load(Path(args.mapping).read_text(encoding="utf-8")) if args.mapping else None
        result = PaperCsvImporter(self._knowledge_store(args)).import_file(args.input, mapping)
        print(f"created: {result['created']}\nskipped: {result['skipped']}")
        return 0

    def _cmd_ideas_list(self, args: argparse.Namespace) -> int:
        """List ideas filtered by person, project or related idea."""
        store = self._knowledge_store(args)
        for entity in store.list("idea"):
            applies = entity.get("applies_to", {}) or {}
            if args.person and args.person not in applies.get("people", []):
                continue
            if args.project and args.project not in applies.get("projects", []):
                continue
            if args.related_to and args.related_to not in applies.get("related_ideas", []):
                continue
            print(f"{entity.get('id')} | {entity.get('visibility', 'shared')} | {entity.get('text', entity.get('name', ''))}")
        return 0

    def _cmd_idea_create(self, args: argparse.Namespace) -> int:
        """Create a researcher-authored idea without requiring an LLM."""
        store = self._knowledge_store(args)
        entity_id = f"idea-{len(store.list('idea')) + 1:03d}"
        entity = {"id": entity_id, "type": "idea", "text": args.text, "visibility": args.visibility,
                  "status": "active", "applies_to": {"people": args.person, "projects": args.project}}
        if args.author:
            entity["author_id"] = args.author
        print(store.save(entity))
        return 0

    def _cmd_hypothesis_create(self, args: argparse.Namespace) -> int:
        """Create a proposed hypothesis derived from an existing idea."""
        store = self._knowledge_store(args)
        idea = store.get("idea", args.idea_id)
        if idea is None:
            raise SystemExit(f"Source idea not found: {args.idea_id}")
        entity_id = f"hypothesis-{len(store.list('hypothesis')) + 1:03d}"
        entity = {"id": entity_id, "type": "hypothesis", "text": args.text,
                  "derived_from": [args.idea_id], "project_id": args.project,
                  "visibility": args.visibility, "status": "proposed", "experiments": []}
        print(store.save(entity))
        return 0

    def _cmd_knowledge_search(self, args: argparse.Namespace) -> int:
        """Search knowledge entities using the built-in lexical index."""
        for item in KnowledgeSearch(self._knowledge_store(args)).search(args.query, args.limit):
            print(f"{item.get('type')}:{item.get('id')} | {item.get('title', item.get('name', item.get('text', '')))}")
        return 0

    def _cmd_knowledge_context(self, args: argparse.Namespace) -> int:
        """Print compact retrieval context grouped by entity type."""
        import yaml
        result = KnowledgeSearch(self._knowledge_store(args)).context(args.query, args.limit)
        print(yaml.safe_dump(result, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_proposal_list(self, args: argparse.Namespace) -> int:
        """List pending and reviewed proposals."""
        for item in self._knowledge_store(args).list("proposal"):
            print(f"{item.get('id')} | {item.get('status', 'proposed')}")
        return 0

    def _cmd_proposal_show(self, args: argparse.Namespace) -> int:
        """Display one proposal as YAML."""
        import yaml
        item = self._knowledge_store(args).get("proposal", args.proposal_id)
        if item is None:
            raise SystemExit(f"Proposal not found: {args.proposal_id}")
        print(yaml.safe_dump(item, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_proposal_edit(self, args: argparse.Namespace) -> int:
        """Replace one proposal payload from a reviewed YAML document."""
        import yaml
        payload = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise SystemExit("Proposal payload must be a YAML mapping")
        ProposalManager(self._knowledge_store(args)).edit(args.proposal_id, payload)
        print(f"{args.proposal_id}: modified")
        return 0

    def _cmd_proposal_review(self, args: argparse.Namespace) -> int:
        """Accept or reject one proposal after human review."""
        ProposalManager(self._knowledge_store(args)).review(
            args.proposal_id, args.decision, replace_existing=bool(getattr(args, "replace", False)))
        print(f"{args.proposal_id}: {'accepted' if args.decision == 'accept' else 'rejected'}")
        return 0

    def _cmd_llm_configure(self, args: argparse.Namespace) -> int:
        """Configure a provider and prompt for its API key without echoing it."""
        import getpass
        key = getpass.getpass("API key (leave empty for local/no-auth endpoint): ")
        LLMConfigStore(args.base_path).configure(args.provider, args.base_url, args.model, key or None, args.provider_type)
        print(f"Configured provider: {args.provider}; model: {args.model}")
        if key:
            print("API key stored outside the project with owner-only permissions (0600 on Unix).")
        return 0

    def _cmd_llm_status(self, args: argparse.Namespace) -> int:
        """Show configured providers and persistent request statuses without secrets."""
        import yaml
        config = LLMConfigStore(args.base_path).read_config()
        print("providers:")
        for name, value in config.get("providers", {}).items():
            print(f"  {name}: {value.get('model')} ({value.get('type')})")
        records = LLMRequestQueue(args.base_path).list()
        print("requests:")
        if not records:
            print("  none")
        for record in records:
            print(f"  {record.get('id')}: {record.get('status')} attempts={record.get('attempts', 0)}")
        return 0

    def _cmd_llm_request_action(self, args: argparse.Namespace) -> int:
        """Retry or cancel one persisted LLM request."""
        queue = LLMRequestQueue(args.base_path)
        if args.action == "retry":
            queue.retry(args.request_id)
        else:
            queue.cancel(args.request_id)
        print(f"{args.request_id}: {args.action}ed")
        return 0

    def _cmd_exchange_export(self, args: argparse.Namespace) -> int:
        """Export knowledge together with an existing experimental archive."""
        import tempfile
        experiment_archive = args.experiment_archive
        if experiment_archive is None:
            with tempfile.TemporaryDirectory() as temporary_directory:
                temporary_archive = Path(temporary_directory) / "research-archive.zip"
                snapshot = ResearchSnapshotBuilder(args.base_path, describe_examples=False).build()
                ArchiveAdapter(args.base_path).create(snapshot, temporary_archive)
                path = ResearchExchange(self._knowledge_store(args)).export(
                    args.output, person=args.person, project=args.project, paper=args.paper, recipient=args.recipient,
                    since=args.since, include_private=args.include_private, experiment_archive=temporary_archive)
        else:
            path = ResearchExchange(self._knowledge_store(args)).export(
                args.output, person=args.person, project=args.project, paper=args.paper, recipient=args.recipient,
                since=args.since, include_private=args.include_private, experiment_archive=experiment_archive)
        print(path)
        return 0

    def _cmd_exchange_import(self, args: argparse.Namespace) -> int:
        """Preview or import a verified research exchange bundle."""
        import yaml
        plan = ResearchExchange(self._knowledge_store(args)).import_bundle(args.input, dry_run=args.dry_run)
        print(yaml.safe_dump(plan, allow_unicode=True, sort_keys=False))
        return 0

    def _snapshot_for_export(self, args: argparse.Namespace):
        """Build an export snapshot with descriptions enabled unless explicitly disabled.

        Example descriptions are enabled by default. Pass ``--no-describe-examples``
        to opt out. The provider import syntax is ``package.module:ProviderClass``.
        """
        describe = bool(getattr(args, "describe_examples", True))
        provider_path = getattr(args, "example_provider", None)
        if not describe:
            if provider_path:
                raise SystemExit("--example-provider cannot be used with --no-describe-examples")
            return ResearchSnapshotBuilder(args.base_path, describe_examples=False).build()
        if not provider_path or ":" not in provider_path:
            raise SystemExit("Example descriptions are enabled by default; pass --example-provider package.module:ProviderClass or opt out with --no-describe-examples")
        module_name, class_name = provider_path.split(":", 1)
        if not module_name or not class_name:
            raise SystemExit("--example-provider must use package.module:ProviderClass")
        try:
            provider_class = getattr(importlib.import_module(module_name), class_name)
            provider = provider_class()
        except (ImportError, AttributeError, TypeError) as exc:
            raise SystemExit(f"Cannot initialize example provider {provider_path}: {exc}") from exc
        if not callable(getattr(provider, "describe", None)):
            raise SystemExit(f"Example provider {provider_path} has no callable describe(example_id)")
        return ResearchSnapshotBuilder(
            args.base_path, example_provider=provider, describe_examples=True
        ).build()

    def _cmd_export_markdown(self, args: argparse.Namespace) -> int:
        """Publish the current research snapshot as a standalone Markdown file.

        Args:
            args: Parsed Markdown export arguments, including ``output``.
        """
        snapshot = self._snapshot_for_export(args)
        try:
            output = MarkdownAdapter().export(snapshot, args.output)
        except FileExistsError as exc:
            raise SystemExit(str(exc)) from exc
        print(output)
        return 0

    def _cmd_export_site(self, args: argparse.Namespace) -> int:
        """Publish the current research snapshot as a fully static HTML site.

        Args:
            args: Parsed site export arguments, including the output directory.
        """
        research_root = Path(args.base_path).resolve()
        destination = Path(args.output).resolve()
        if destination == research_root or research_root in destination.parents:
            raise SystemExit("Static site output must be outside the research data directory")
        snapshot = self._snapshot_for_export(args)
        try:
            output = StaticSiteAdapter().export(snapshot, args.output)
        except FileExistsError as exc:
            raise SystemExit(str(exc)) from exc
        print(output)
        return 0

    def _cmd_status(self, args: argparse.Namespace) -> int:
        """Print execution and review state of the active run.

        Args:
            args: Parsed ``status`` command arguments.
        """
        storage = self._storage(args)
        active = storage.get_active()
        if active is None:
            print("active: none")
            return 0
        run = self._load_run(storage, active)
        print(f"run_id: {run.run_id}")
        print(f"execution.status: {run.execution.status}")
        print(f"review.status: {run.review.status}")
        return 0

    def _cmd_simulation_run(self, args: argparse.Namespace) -> int:
        """Run a simulation and write its JSON result."""
        import json
        from remgu.simulation import SimulationConfig, SimulationExperiment, RemoveEdgeOperator
        if args.nodes_per_community < 1:
            raise SystemExit("--nodes-per-community must be positive")
        config = SimulationConfig(seed=args.seed,
                                  community_sizes=(args.nodes_per_community, args.nodes_per_community),
                                  edge_probability=args.edge_probability,
                                  critical_bridge=True)
        operators = [RemoveEdgeOperator((args.nodes_per_community - 1, args.nodes_per_community))] if args.remove_bridge else []
        result = SimulationExperiment(config).run(operators)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        print(output)
        return 0 if result.status == "completed" else 1

    def _cmd_simulation_report(self, args: argparse.Namespace) -> int:
        """Create a self-contained HTML report from a saved simulation result."""
        import json
        from remgu.visualization import StaticHtmlReport
        input_path = Path(args.input)
        if not input_path.is_file():
            raise SystemExit(f"Simulation result not found: {input_path}")
        try:
            result = json.loads(input_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Cannot read simulation result: {exc}") from exc
        output = StaticHtmlReport().render(result, args.output)
        print(output)
        return 0

    def _cmd_simulation_dashboard(self, args: argparse.Namespace) -> int:
        """Serve saved experiment state with best-effort live resource sampling."""
        import json
        import time
        from remgu.dashboard import DashboardServer
        from remgu.visualization import ResourceMonitor
        input_path = Path(args.input)
        if not input_path.is_file():
            raise SystemExit(f"Simulation result not found: {input_path}")
        try:
            result = json.loads(input_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Cannot read simulation result: {exc}") from exc
        monitor = ResourceMonitor()
        dashboard = DashboardServer({"experiment_id": result.get("experiment_id"),
                                     "status": result.get("status"), "metrics": result.get("metrics", {}),
                                     "world": result.get("world", {}),
                                     "note": "The saved experiment is complete; live resource values describe this dashboard process."},
                                    port=args.port)
        print(dashboard.start(), flush=True)
        try:
            while True:
                dashboard.update_state({"live_resources": monitor.sample()})
                time.sleep(1.0)
        except KeyboardInterrupt:
            dashboard.stop()
        return 0

    def _cmd_previous(self, args: argparse.Namespace) -> int:
        """Print recent runs in chronological order.

        Args:
            args: Parsed ``previous`` command arguments, including ``limit``.
        """
        storage = self._storage(args)
        run_ids = storage.list_run_ids()[-args.limit:]
        if not run_ids:
            print("runs: none")
            return 0
        for run_id in run_ids:
            run = self._load_run(storage, run_id)
            motivation = run.research.motivation
            reference = f" -> {motivation.reference}" if motivation.reference else ""
            hypothesis = " ".join(run.research.hypothesis.split())
            print(f"{run.run_id} | execution={run.execution.status} | review={run.review.status} | motivation={motivation.type}{reference} | hypothesis={hypothesis}")
        return 0

    @staticmethod
    def _parse_time(value: object) -> datetime | None:
        """Parse a persisted ISO timestamp for CLI deserialization.

        Args:
            value: YAML timestamp value or ``None``.
        """
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))

    @staticmethod
    def _print_report(report: ConsistencyReport) -> None:
        """Print a consistency report in stable human-readable form.

        Args:
            report: Consistency report returned by ``ResearchChecker``.
        """
        print(f"completed runs: {len(report.completed_runs)}")
        print(f"runs with hypotheses: {len(report.runs_with_hypotheses)}")
        if report.issues:
            print("issues:")
            for issue in report.issues:
                print(f"  {issue.severity}: {issue.run_id}: {issue.code}: {issue.message}")
        else:
            print("issues: none")


CLI = ResearchCli()
"""Default CLI instance used by the module-level console entry point."""


main = CLI.main
"""Bound command-line entry point retained for backwards compatibility."""


if __name__ == "__main__":
    raise SystemExit(CLI.main())

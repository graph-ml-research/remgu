# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Command-line interface for ReMgu research lifecycle operations."""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import re
import sys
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
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from remgu.knowledge.extraction_service import ExtractionService
from remgu.knowledge.cross_paper_analyzer import CrossPaperAnalyzer
from remgu.knowledge.idea_manager import IdeaManager
from remgu.knowledge.hypothesis_manager import HypothesisManager
from remgu.knowledge.schema_migrator import SchemaMigrator
from remgu.knowledge.paper_attachment_manager import PaperAttachmentManager
from remgu.knowledge.telegram_export_importer import TelegramExportImporter
from remgu.knowledge.research_discovery import ResearchMaterialManager, PublicationSearch
from remgu.knowledge.dataset_search import DatasetSearch
from remgu.knowledge.openreview_adapter import OpenReviewAdapter
from remgu.knowledge.search_session import SearchSessionManager
from remgu.knowledge.provenance import ExpertAssessmentManager
from remgu.knowledge.bibliography_importer import BibliographyImporter
from remgu.knowledge.paper_metadata_resolver import PaperMetadataResolver
from remgu.knowledge.research_matcher import ResearchMatcher
from remgu.knowledge.literature_ranker import LocalLiteratureRanker
from remgu.research_ui import ResearchUIServer


class ResearchCli:
    """Own the argument parser and command handlers for the ``research`` CLI."""

    def __init__(self) -> None:
        """Create the CLI parser and register all supported commands.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.parser = self._build_parser()
        """Argument parser used by the CLI entry point."""

    def main(self, argv: Sequence[str] | None = None) -> int:
        """Parse arguments and execute the selected command.
        
        Args:
            argv: Optional command-line arguments without the executable name.
        
        Returns:
            int: The int produced by this operation: parse arguments and execute the selected command.
        """
        args = self.parser.parse_args(argv)
        return args.func(args)

    def _build_parser(self) -> argparse.ArgumentParser:
        """Construct the complete ``research`` command parser.
        
        Returns:
            argparse.ArgumentParser: The argparse.ArgumentParser produced by this operation: construct the complete ``research`` command parser.
        """
        parser = argparse.ArgumentParser(prog="research")
        parser.add_argument("--version", "-v", action="version",
                            version=f"ReMgu {self._version()}")
        parser.add_argument("--base-path", default=".research")
        subparsers = parser.add_subparsers(dest="command", required=True)
        show = subparsers.add_parser("show", help="Open the local Research UI")
        show.add_argument("material_id", nargs="?", help="Optional material ID to highlight")
        show.add_argument("--no-browser", action="store_true", help="Print the URL without opening a browser")
        show.add_argument("--host", default="127.0.0.1", help="Interface address (default: loopback only; other hosts expose the UI)")
        show.add_argument("--port", type=int, default=8765, help="TCP port (default: 8765)")
        show.set_defaults(func=self._cmd_show)
        match = subparsers.add_parser("match", help="Find ontology candidates for an extraction proposal")
        match.add_argument("proposal_id")
        match.add_argument("--concept", help="Match only this extracted concept ID")
        match.add_argument("--limit", type=int, default=10, help="Candidates per concept (1–30)")
        match.add_argument("--llm", action="store_true", help="Evaluate all candidate pairs in one LLM request")
        match.add_argument("--provider", help="Configured provider for optional LLM evaluation")
        match.add_argument("--allow-private-external", action="store_true",
                           help="Explicitly allow private source context to be sent to an external provider")
        match.set_defaults(func=self._cmd_match)
        match_review = subparsers.add_parser("match-review", help="Record an explicit decision for an ontology match")
        match_review.add_argument("proposal_id")
        match_review.add_argument("concept_id")
        match_review.add_argument("candidate_id")
        match_review.add_argument("decision", choices=("accept", "reject", "defer"))
        match_review.add_argument("--relation", default="related")
        match_review.add_argument("--explanation", default="")
        match_review.add_argument("--create-relation", action="store_true",
                                  help="Create a canonical relation after an accepted decision")
        match_review.set_defaults(func=self._cmd_match_review)
        literature = subparsers.add_parser("literature", help="Rank related publications in the local workspace")
        literature.add_argument("material_id", help="Reference paper or Discovery material ID")
        literature.add_argument("--limit", type=int, default=10)
        literature.add_argument("--material-type", help="Filter by stored material subtype")
        literature.add_argument("--year-from", type=int, help="Inclusive earliest publication year")
        literature.add_argument("--year-to", type=int, help="Inclusive latest publication year")
        literature.set_defaults(func=self._cmd_literature)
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
        add = subparsers.add_parser("add", help="Add a research material from a URL or metadata")
        add.add_argument("source", nargs="?", help="URL, DOI, arXiv ID, or material type")
        add.add_argument("extra_source", nargs="?", help="URL when the first argument is a material type")
        add.add_argument("--type", dest="material_type", default="paper",
                         choices=("paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"))
        self._add_material_options(add)
        add.set_defaults(func=self._cmd_research_add)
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
        migrate = knowledge_sub.add_parser("migrate", help="Preview or explicitly apply schema migrations")
        migrate.add_argument("--apply", action="store_true", help="Write migrated records; default is preview only")
        migrate.set_defaults(func=self._cmd_knowledge_migrate)
        papers = subparsers.add_parser("papers", help="Manage scientific papers")
        papers_sub = papers.add_subparsers(dest="papers_command", required=True)
        papers_import = papers_sub.add_parser("import")
        papers_import.add_argument("input")
        papers_import.add_argument("--mapping", help="YAML mapping of canonical fields to CSV headers")
        papers_import.set_defaults(func=self._cmd_papers_import)
        papers_attach = papers_sub.add_parser("attach-pdf", help="Attach a source PDF to a paper")
        papers_attach.add_argument("paper_id")
        papers_attach.add_argument("input")
        papers_attach.add_argument("--extract-text", action="store_true")
        papers_attach.set_defaults(func=self._cmd_papers_attach_pdf)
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
        ideas_create.add_argument("--paper", action="append", default=[])
        ideas_create.add_argument("--concept", action="append", default=[])
        ideas_create.add_argument("--method", action="append", default=[])
        ideas_create.add_argument("--hypothesis", action="append", default=[])
        ideas_create.add_argument("--experiment", action="append", default=[])
        ideas_create.add_argument("--related-idea", action="append", default=[])
        ideas_create.set_defaults(func=self._cmd_idea_create)
        hypothesis = subparsers.add_parser("hypothesis", help="Manage research hypotheses")
        hypothesis_sub = hypothesis.add_subparsers(dest="hypothesis_command", required=True)
        hypothesis_create = hypothesis_sub.add_parser("create")
        hypothesis_create.add_argument("--from", dest="idea_id", required=True)
        hypothesis_create.add_argument("--text", required=True)
        hypothesis_create.add_argument("--project")
        hypothesis_create.add_argument("--visibility", choices=("private", "shared", "public"), default="private")
        hypothesis_create.add_argument("--person", action="append", default=[])
        hypothesis_create.add_argument("--paper", action="append", default=[])
        hypothesis_create.add_argument("--concept", action="append", default=[])
        hypothesis_create.add_argument("--method", action="append", default=[])
        hypothesis_create.set_defaults(func=self._cmd_hypothesis_create)
        hypothesis_status = hypothesis_sub.add_parser("status")
        hypothesis_status.add_argument("hypothesis_id")
        hypothesis_status.add_argument("status", choices=("proposed", "under_review", "accepted", "planned", "active", "testing", "supported", "rejected", "inconclusive", "archived"))
        hypothesis_status.add_argument("--interpretation")
        hypothesis_status.set_defaults(func=self._cmd_hypothesis_status)
        hypothesis_link = hypothesis_sub.add_parser("link-run")
        hypothesis_link.add_argument("hypothesis_id")
        hypothesis_link.add_argument("run_id")
        hypothesis_link.add_argument("--annotation")
        hypothesis_link.set_defaults(func=self._cmd_hypothesis_link_run)
        hypothesis_result = hypothesis_sub.add_parser("link-result")
        hypothesis_result.add_argument("hypothesis_id")
        hypothesis_result.add_argument("result_id")
        hypothesis_result.set_defaults(func=self._cmd_hypothesis_link_result)
        search = subparsers.add_parser("search", help="Search research knowledge")
        search.add_argument("query")
        search.add_argument("--limit", type=int, default=20)
        search.add_argument("--type", dest="entity_type")
        search.set_defaults(func=self._cmd_knowledge_search)
        context = subparsers.add_parser("context", help="Retrieve compact ontology context")
        context.add_argument("query")
        context.add_argument("--limit", type=int, default=30)
        context.add_argument("--max-chars", type=int, default=12000)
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
            proposal_action.add_argument("--select", action="append", help="Review only this entity ID; repeat for multiple items")
            proposal_action.add_argument("--reviewer", help="Reviewer person ID")
            if action == "accept":
                proposal_action.add_argument("--replace", action="store_true", help="Explicitly replace an existing canonical entity")
            proposal_action.set_defaults(func=self._cmd_proposal_review, decision=action)
        llm = subparsers.add_parser("llm", help="Configure providers and inspect persistent LLM requests")
        llm_sub = llm.add_subparsers(dest="llm_command", required=True)
        llm_configure = llm_sub.add_parser("configure")
        llm_configure.add_argument("--provider", required=True)
        llm_configure.add_argument("--base-url")
        llm_configure.add_argument("--model", required=True)
        llm_configure.add_argument("--provider-type", default="openai_compatible",
                                   choices=("openai_compatible", "deepseek", "openai", "mistral",
                                            "perplexity", "gigachat", "ollama"))
        llm_configure.add_argument("--scope", default="GIGACHAT_API_PERS")
        llm_configure.add_argument("--oauth-url")
        llm_configure.add_argument("--ca-bundle")
        llm_configure.add_argument("--task", action="append", default=[],
                                   help="Assign this task to the configured provider; repeat as needed")
        llm_configure.add_argument("--temperature", type=float, default=0.0)
        llm_configure.add_argument("--max-tokens", type=int, default=6000)
        llm_configure.add_argument("--timeout", type=int, default=60)
        llm_configure.set_defaults(func=self._cmd_llm_configure)
        llm_usage = llm_sub.add_parser("usage", help="Summarize recorded LLM usage and cost for a date range")
        llm_usage.add_argument("--since", help="First UTC date to include (YYYY-MM-DD)")
        llm_usage.add_argument("--until", help="Last UTC date to include (YYYY-MM-DD)")
        llm_usage.set_defaults(func=self._cmd_llm_usage)
        llm_limits = llm_sub.add_parser("limits")
        llm_limits.add_argument("--max-requests-per-day", type=int)
        llm_limits.add_argument("--max-tokens-per-request", type=int)
        llm_limits.add_argument("--max-cost-per-day", type=float)
        llm_limits.add_argument("--currency")
        llm_limits.add_argument("--clear", action="store_true")
        llm_limits.set_defaults(func=self._cmd_llm_limits)
        llm_pricing = llm_sub.add_parser("pricing")
        llm_pricing.add_argument("--provider", required=True)
        llm_pricing.add_argument("--model", required=True)
        llm_pricing.add_argument("--input-per-million", type=float, required=True)
        llm_pricing.add_argument("--output-per-million", type=float, required=True)
        llm_pricing.add_argument("--currency", default="USD")
        llm_pricing.set_defaults(func=self._cmd_llm_pricing)
        for llm_action in ("status", "queue"):
            llm_item = llm_sub.add_parser(llm_action)
            llm_item.set_defaults(func=self._cmd_llm_status)
        llm_run = llm_sub.add_parser("run")
        llm_run.add_argument("request_id")
        llm_run.set_defaults(func=self._cmd_llm_run)
        llm_dispatch = llm_sub.add_parser("dispatch")
        llm_dispatch.add_argument("--limit", type=int, default=10)
        llm_dispatch.set_defaults(func=self._cmd_llm_dispatch)
        llm_fallback = llm_sub.add_parser("fallback")
        llm_fallback.add_argument("--enable", action="store_true")
        llm_fallback.add_argument("--disable", action="store_true")
        llm_fallback.add_argument("--providers", nargs="*", default=[])
        llm_fallback.set_defaults(func=self._cmd_llm_fallback)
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
        extract = subparsers.add_parser("extract", help="Extract knowledge into a human-review proposal")
        extract.add_argument("source", help="Paper ID or papers/<paper-id>/")
        extract.add_argument("--comments", action="store_true", help="Extract researcher comments and ideas from a Paper")
        extract.add_argument("--material", action="store_true", help="Treat source as a Research Discovery material ID")
        extract.add_argument("--provider")
        extract.add_argument("--allow-private-external", action="store_true")
        extract.set_defaults(func=self._cmd_extract)
        analyze = subparsers.add_parser("analyze", help="Analyze relations across research papers")
        analyze.add_argument("target", choices=("papers",))
        analyze.add_argument("paper_ids", nargs="+")
        analyze.add_argument("--provider")
        analyze.add_argument("--allow-private-external", action="store_true")
        analyze.set_defaults(func=self._cmd_analyze_papers)
        draft = subparsers.add_parser("draft", help="Prepare research communication drafts")
        draft_sub = draft.add_subparsers(dest="draft_command", required=True)
        draft_reply = draft_sub.add_parser("reply", help="Prepare an editable reply based on a Discussion and selected Papers")
        draft_reply.add_argument("--from", dest="from_discussion", required=True, help="Source Discussion material ID")
        draft_reply.add_argument("--with-papers", default="", help="Comma-separated Paper IDs to include")
        draft_reply.add_argument("--format", choices=("reply", "email", "message"), default="reply")
        draft_reply.add_argument("--language", default="Russian")
        draft_reply.add_argument("--style", default="clear, evidence-based, collegial")
        draft_reply.add_argument("--provider")
        draft_reply.add_argument("--allow-private-external", action="store_true")
        draft_reply.set_defaults(func=self._cmd_draft_reply)
        discovery = subparsers.add_parser("discovery", help="Manage Research Discovery materials and external search")
        discovery_sub = discovery.add_subparsers(dest="discovery_command", required=True)
        material_add = discovery_sub.add_parser("add", help="Register a research material")
        material_add.add_argument("type", choices=("paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"))
        material_add.add_argument("source", nargs="?", help="URL, DOI, or provider-specific identifier")
        self._add_material_options(material_add)
        material_add.set_defaults(func=self._cmd_discovery_add)
        material_list = discovery_sub.add_parser("list", help="List registered research materials")
        material_list.add_argument("--type", choices=("paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"))
        material_list.set_defaults(func=self._cmd_discovery_list)
        material_attach = discovery_sub.add_parser("attach", help="Attach a local file or URL representation")
        material_attach.add_argument("material_id")
        material_attach.add_argument("source")
        material_attach.add_argument("--type", dest="representation_type")
        material_attach.set_defaults(func=self._cmd_discovery_attach)
        paper_search = discovery_sub.add_parser("search-papers", help="Search OpenAlex, Crossref and Semantic Scholar")
        paper_search.add_argument("query")
        paper_search.add_argument("--provider", action="append", choices=("openalex", "crossref", "semantic_scholar"))
        paper_search.add_argument("--timeout", type=float, default=12.0)
        paper_search.set_defaults(func=self._cmd_discovery_search)
        bibliography_import = discovery_sub.add_parser("import-bibliography", help="Import BibTeX or RIS records")
        bibliography_import.add_argument("input")
        bibliography_import.set_defaults(func=self._cmd_discovery_import_bibliography)
        dataset_search = discovery_sub.add_parser("search-datasets", help="Search dataset catalogs")
        dataset_search.add_argument("query")
        dataset_search.add_argument("--provider", action="append", choices=DatasetSearch.PROVIDERS)
        dataset_search.set_defaults(func=self._cmd_discovery_search_datasets)
        openreview_search = discovery_sub.add_parser("search-openreview", help="Search OpenReview submissions")
        openreview_search.add_argument("query")
        openreview_search.add_argument("--venue")
        openreview_search.add_argument("--year", type=int)
        openreview_search.add_argument("--status")
        openreview_search.set_defaults(func=self._cmd_discovery_search_openreview)
        session_decide = discovery_sub.add_parser("decide", help="Record a decision for a search candidate")
        session_decide.add_argument("session_id")
        session_decide.add_argument("candidate_id")
        session_decide.add_argument("decision", choices=sorted(SearchSessionManager.DECISIONS))
        session_decide.add_argument("--note")
        session_decide.add_argument("--target-material", help="Existing material ID required for link")
        session_decide.set_defaults(func=self._cmd_discovery_decide)
        assess = discovery_sub.add_parser("assess", help="Record an expert assessment")
        assess.add_argument("subject_id")
        assess.add_argument("--author", required=True)
        assess.add_argument("--rating", type=int, choices=range(1, 6), required=True)
        assess.add_argument("--rationale", required=True)
        assess.add_argument("--context", default="")
        assess.set_defaults(func=self._cmd_discovery_assess)
        telegram = subparsers.add_parser("telegram", help="Import Telegram Desktop JSON as proposals")
        telegram_sub = telegram.add_subparsers(dest="telegram_command", required=True)
        telegram_import = telegram_sub.add_parser("import")
        telegram_import.add_argument("input")
        telegram_import.add_argument("--chat")
        telegram_import.set_defaults(func=self._cmd_telegram_import)
        previous = subparsers.add_parser("previous")
        previous.add_argument("--limit", type=int, default=5)
        previous.set_defaults(func=self._cmd_previous)
        return parser

    def _cmd_literature(self, args: argparse.Namespace) -> int:
        """Rank local publications by shared canonical research knowledge.

        Args:
            args: Parsed reference material ID and result limit.

        Returns:
            int: Zero after ranked related publications are displayed.
        """
        import yaml
        results = LocalLiteratureRanker(self._knowledge_store(args)).rank(
            args.material_id, args.limit, args.material_type, args.year_from, args.year_to
        )
        print(yaml.safe_dump(results, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_show(self, args: argparse.Namespace) -> int:
        """Start the local Research UI and optionally highlight one material.

        Args:
            args: Parsed host, port, browser and material options.

        Returns:
            int: Zero after the UI server exits normally.
        """
        if not 0 <= args.port <= 65535:
            raise SystemExit("Port must be between 0 and 65535")
        if args.material_id:
            canonical = self._knowledge_store(args).get("paper", args.material_id)
            discovered = ResearchMaterialManager(args.base_path).get(args.material_id)
            if canonical is None and discovered is None:
                raise SystemExit(f"Research material not found: {args.material_id}")
        server = ResearchUIServer(args.base_path, args.host, args.port)
        try:
            server.serve(args.material_id, open_browser=not args.no_browser)
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from exc
        return 0

    def _cmd_match(self, args: argparse.Namespace) -> int:
        """Save explainable local ontology candidates on an extraction proposal.

        Args:
            args: Parsed proposal ID, optional concept ID and candidate limit.

        Returns:
            int: Zero after candidate results are saved and displayed.
        """
        if not 1 <= args.limit <= 30:
            raise SystemExit("Candidate limit must be between 1 and 30")
        store = self._knowledge_store(args)
        proposal = store.get("proposal", args.proposal_id)
        if proposal is None:
            raise SystemExit(f"Proposal not found: {args.proposal_id}")
        matcher = ResearchMatcher(store)
        if args.concept:
            payload = proposal.get("payload") or {}
            entities = payload.get("entities", []) if isinstance(payload, dict) else []
            if not isinstance(entities, list):
                entities = []
            legacy = payload.get("concepts", []) if isinstance(payload, dict) else []
            if isinstance(legacy, dict):
                legacy = legacy.get("proposed", []) or legacy.get("items", [])
            for item in legacy if isinstance(legacy, list) else []:
                if isinstance(item, dict):
                    normalized = dict(item)
                    normalized.setdefault("type", "concept")
                    entities.append(normalized)
            selected = [item for item in entities if isinstance(item, dict)
                        and item.get("type") == "concept"
                        and str(item.get("id")) == args.concept]
            if not selected:
                raise SystemExit(f"Concept not found in proposal {args.proposal_id}: {args.concept}")
            matches = {args.concept: matcher.match_concept(selected[0], args.limit)}
        else:
            matches = matcher.match_proposal(proposal, args.limit)
        llm_status = None
        if args.llm:
            matches, llm_status = matcher.evaluate_candidates(
                proposal, matches, args.provider, args.allow_private_external
            )
        proposal["match_candidates"] = matches
        if llm_status is not None:
            proposal["match_llm"] = llm_status
        proposal["match_status"] = "pending_review"
        store.save(proposal, overwrite=True)
        import yaml
        print(yaml.safe_dump(matches, allow_unicode=True, sort_keys=False))
        if llm_status and llm_status.get("status") == "failed":
            print(f"LLM evaluation unavailable; local candidates were retained: {llm_status.get('error', 'unknown error')}")
        print("Ontology unchanged: review candidates before creating or merging relations.")
        return 0

    def _cmd_match_review(self, args: argparse.Namespace) -> int:
        """Persist a candidate decision and optionally create an accepted relation.

        Args:
            args: Proposal, extracted concept, canonical candidate and review decision.

        Returns:
            int: Zero after the review decision is persisted.
        """
        store = self._knowledge_store(args)
        matcher = ResearchMatcher(store)
        result = matcher.record_decision(
            args.proposal_id, args.concept_id, args.candidate_id,
            args.decision, args.relation, args.explanation,
        )
        if args.create_relation:
            if args.decision != "accept":
                raise SystemExit("--create-relation requires decision=accept")
            relation_id = matcher.create_accepted_relation(
                args.proposal_id, args.concept_id, args.candidate_id
            )
            print(f"Created relation: {relation_id}")
        import yaml
        print(yaml.safe_dump(result, allow_unicode=True, sort_keys=False))
        return 0

    def _storage(self, args: argparse.Namespace) -> FileStorage:
        """Create storage from parsed CLI arguments.
        
        Args:
            args: Parsed namespace containing ``base_path``.
        
        Returns:
            FileStorage: The FileStorage produced by this operation: create storage from parsed CLI arguments.
        """
        return FileStorage(Path(args.base_path))

    def _load_run(self, storage: FileStorage, run_id: str) -> Run:
        """Load a persisted run for CLI operations.
        
        Args:
            storage: Storage service containing the run.
            run_id: Identifier of the run to load.
        
        Returns:
            Run: The Run produced by this operation: load a persisted run for CLI operations.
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
        
        Returns:
            int: The int produced by this operation: create and activate a new research run from CLI arguments.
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
        
        Returns:
            int: The int produced by this operation: attach human review to a completed run.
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
        
        Returns:
            int: The int produced by this operation: restore an active pointer for a running run.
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
        
        Returns:
            int: The int produced by this operation: run read-only src consistency analysis and print its report.
        """
        storage = self._storage(args)
        report = ResearchChecker(storage).check()
        self._print_report(report)
        return 0

    def _cmd_update(self, args: argparse.Namespace) -> int:
        """Build a read-only research snapshot and print its summary.
        
        Args:
            args: Parsed ``update`` command arguments.
        
        Returns:
            int: The int produced by this operation: build a read-only research snapshot and print its summary.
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
        
        Returns:
            int: The int produced by this operation: build a snapshot and publish it as a self-contained ZIP archive.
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
        """Return the knowledge store sharing the existing research root.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            KnowledgeStore: The knowledge store sharing the existing research root.
        """
        store = KnowledgeStore(args.base_path)
        store.initialize()
        return store

    def _cmd_knowledge_add(self, args: argparse.Namespace) -> int:
        """Add one typed entity from a YAML document.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: add one typed entity from a YAML document.
        """
        import yaml
        data = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise SystemExit("Knowledge input must be a YAML mapping")
        print(self._knowledge_store(args).save(data))
        return 0

    def _cmd_knowledge_check(self, args: argparse.Namespace) -> int:
        """Validate the canonical knowledge graph.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: validate the canonical knowledge graph.
        """
        validator = KnowledgeValidator(self._knowledge_store(args))
        errors = validator.validate()
        if errors:
            for error in errors:
                print(f"ERROR: {error}")
            return 1
        print("Knowledge validation: OK")
        for warning in validator.warnings:
            print(f"WARNING: {warning}")
        return 0

    def _cmd_papers_import(self, args: argparse.Namespace) -> int:
        """Import paper metadata from CSV without changing the source file.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: import paper metadata from CSV without changing the source file.
        """
        import yaml
        mapping = yaml.safe_load(Path(args.mapping).read_text(encoding="utf-8")) if args.mapping else None
        result = PaperCsvImporter(self._knowledge_store(args)).import_file(args.input, mapping)
        print(f"created: {result['created']}\nskipped: {result['skipped']}")
        return 0

    def _cmd_ideas_list(self, args: argparse.Namespace) -> int:
        """List ideas filtered by person, project or related idea.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: list ideas filtered by person, project or related idea.
        """
        store = self._knowledge_store(args)
        for entity in IdeaManager(store).list(args.person, args.project, args.related_to):
            print(f"{entity.get('id')} | {entity.get('visibility', 'shared')} | {entity.get('text', entity.get('name', ''))}")
        return 0

    def _cmd_idea_create(self, args: argparse.Namespace) -> int:
        """Create a researcher-authored idea without requiring an LLM.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: create a researcher-authored idea without requiring an LLM.
        """
        store = self._knowledge_store(args)
        entity_id = IdeaManager(store).create(
            args.text, args.visibility, args.author, args.person, args.project,
            related_ideas=args.related_idea, related_papers=args.paper,
            related_concepts=args.concept, related_methods=args.method,
            hypotheses=args.hypothesis, experiments=args.experiment,
        )
        print(store.entity_path("idea", entity_id))
        return 0

    def _cmd_hypothesis_create(self, args: argparse.Namespace) -> int:
        """Create a proposed hypothesis derived from an existing idea.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: create a proposed hypothesis derived from an existing idea.
        """
        store = self._knowledge_store(args)
        entity_id = HypothesisManager(store).create_from_idea(
            args.idea_id, args.text, args.project, args.visibility,
            people=args.person, related_papers=args.paper,
            related_concepts=args.concept, related_methods=args.method,
        )
        print(store.entity_path("hypothesis", entity_id))
        return 0

    def _cmd_knowledge_search(self, args: argparse.Namespace) -> int:
        """Search knowledge entities using the built-in lexical index.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: search knowledge entities using the built-in lexical index.
        """
        for item in KnowledgeSearch(self._knowledge_store(args)).search(args.query, args.limit, args.entity_type):
            print(f"{item.get('type')}:{item.get('id')} | {item.get('title', item.get('name', item.get('text', '')))}")
        return 0

    def _cmd_knowledge_context(self, args: argparse.Namespace) -> int:
        """Print compact retrieval context grouped by entity type.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: print compact retrieval context grouped by entity type.
        """
        import yaml
        result = KnowledgeSearch(self._knowledge_store(args)).context(args.query, args.limit, args.max_chars)
        print(yaml.safe_dump(result, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_proposal_list(self, args: argparse.Namespace) -> int:
        """List pending and reviewed proposals.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: list pending and reviewed proposals.
        """
        for item in self._knowledge_store(args).list("proposal"):
            print(f"{item.get('id')} | {item.get('status', 'proposed')}")
        return 0

    def _cmd_proposal_show(self, args: argparse.Namespace) -> int:
        """Display one proposal as YAML.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: display one proposal as YAML.
        """
        import yaml
        item = self._knowledge_store(args).get("proposal", args.proposal_id)
        if item is None:
            raise SystemExit(f"Proposal not found: {args.proposal_id}")
        print(yaml.safe_dump(item, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_proposal_edit(self, args: argparse.Namespace) -> int:
        """Replace one proposal payload from a reviewed YAML document.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: replace one proposal payload from a reviewed YAML document.
        """
        import yaml
        payload = yaml.safe_load(Path(args.input).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise SystemExit("Proposal payload must be a YAML mapping")
        ProposalManager(self._knowledge_store(args)).edit(args.proposal_id, payload)
        print(f"{args.proposal_id}: modified")
        return 0

    def _cmd_proposal_review(self, args: argparse.Namespace) -> int:
        """Accept or reject one proposal after human review.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: accept or reject one proposal after human review.
        """
        accepted = ProposalManager(self._knowledge_store(args)).review(
            args.proposal_id, args.decision,
            replace_existing=bool(getattr(args, "replace", False)),
            selected_items=getattr(args, "select", None),
            reviewer=getattr(args, "reviewer", None),
        )
        suffix = f" ({', '.join(accepted)})" if accepted else ""
        print(f"{args.proposal_id}: {'accepted' if args.decision == 'accept' else 'rejected'}{suffix}")
        return 0

    def _cmd_llm_configure(self, args: argparse.Namespace) -> int:
        """Configure a provider using an environment key, saved key, or hidden prompt.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: configure a provider and prompt for its API key without echoing it.
        """
        import getpass
        config_store = LLMConfigStore(args.base_path)
        environment_key = config_store.get_environment_key(args.provider, args.provider_type)
        environment_name = config_store.get_environment_key_name(args.provider, args.provider_type)
        stored_key = config_store.get_stored_key(args.provider)
        entered_key = None
        if not environment_key and not stored_key:
            entered_key = getpass.getpass("API key (leave empty for local/no-auth endpoint): ").strip() or None
        options = {}
        if args.provider_type == "gigachat":
            options = {"scope": args.scope, "oauth_url": args.oauth_url, "ca_bundle": args.ca_bundle}
        config_store.configure(
            args.provider, args.base_url or "", args.model, entered_key, args.provider_type,
            tasks={task: args.provider for task in args.task},
            generation={"temperature": args.temperature, "max_tokens": args.max_tokens},
            provider_options={**options, "timeout": args.timeout},
        )
        print(f"Configured provider: {args.provider}; model: {args.model}")
        if environment_key:
            print(f"Using API key from environment variable {environment_name}; the key was not copied to a file.")
        elif stored_key:
            print("Using the API key already stored in the user configuration.")
        elif entered_key:
            if config_store.secret_permissions_secure():
                print("Warning: API key is stored in a regular file outside the project; Unix permissions are owner-only (0600).")
            else:
                print("WARNING: Could not verify owner-only permissions on the API-key file.")
        return 0

    def _cmd_llm_status(self, args: argparse.Namespace) -> int:
        """Show configured providers and persistent request statuses without secrets.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: show configured providers and persistent request statuses without secrets.
        """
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
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date()
        attempts_today = 0
        costs: dict[str, float] = {}
        unknown_costs = 0
        for record in records:
            for timestamp in record.get("attempt_timestamps", []):
                try:
                    if datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).date() == today:
                        attempts_today += 1
                except ValueError:
                    continue
            timestamp = record.get("cost_timestamp")
            if timestamp:
                try:
                    is_today = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).date() == today
                except ValueError:
                    is_today = False
                if is_today and record.get("cost_unknown"):
                    unknown_costs += 1
                if is_today and record.get("cost") is not None:
                    currency = str(record.get("cost_currency") or "unknown")
                    costs[currency] = costs.get(currency, 0.0) + float(record["cost"])
        print(f"today (UTC): attempts={attempts_today}")
        if costs:
            print("  estimated cost: " + ", ".join(f"{value:.6f} {currency}" for currency, value in sorted(costs.items())))
        else:
            print("  estimated cost: no priced usage recorded")
        if unknown_costs:
            print(f"  requests with unknown usage: {unknown_costs}")
        limits = config.get("limits", {}) or {}
        print(f"limits: {limits}")
        return 0

    def _cmd_llm_request_action(self, args: argparse.Namespace) -> int:
        """Retry or cancel one persisted LLM request.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: retry or cancel one persisted LLM request.
        """
        queue = LLMRequestQueue(args.base_path)
        if args.action == "retry":
            queue.retry(args.request_id)
        else:
            queue.cancel(args.request_id)
        print(f"{args.request_id}: {args.action}ed")
        return 0

    def _cmd_llm_run(self, args: argparse.Namespace) -> int:
        """Execute one persisted LLM request.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: execute one persisted LLM request.
        """
        response = LLMRequestRunner(args.base_path).run_one(args.request_id)
        print(response)
        return 0

    def _cmd_llm_dispatch(self, args: argparse.Namespace) -> int:
        """Dispatch a bounded batch of pending LLM requests.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: dispatch a bounded batch of pending LLM requests.
        """
        import yaml
        result = LLMRequestRunner(args.base_path).dispatch_pending(args.limit)
        print(yaml.safe_dump(result, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_llm_usage(self, args: argparse.Namespace) -> int:
        """Summarize persisted token usage and known or unknown costs.

        Args:
            args: Parsed optional inclusive UTC start and end dates.

        Returns:
            int: Zero after the usage summary is printed.
        """
        from datetime import date

        try:
            start = date.fromisoformat(args.since) if args.since else None
            end = date.fromisoformat(args.until) if args.until else None
        except ValueError as exc:
            raise SystemExit("Usage dates must use YYYY-MM-DD format") from exc
        if start and end and start > end:
            raise SystemExit("--since must not be later than --until")
        records = LLMRequestQueue(args.base_path).list()
        totals = {"input_tokens": 0, "output_tokens": 0}
        costs: dict[str, float] = {}
        unknown_costs = 0
        included = 0
        for record in records:
            if record.get("status") != "completed":
                continue
            timestamp = record.get("cost_timestamp") or record.get("updated_at")
            if not timestamp:
                continue
            try:
                request_date = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).date()
            except ValueError:
                continue
            if start and request_date < start or end and request_date > end:
                continue
            included += 1
            usage = record.get("usage") or {}
            totals["input_tokens"] += int(usage.get("prompt_tokens", 0) or 0)
            totals["output_tokens"] += int(usage.get("completion_tokens", 0) or 0)
            if record.get("cost_unknown") or record.get("cost") is None:
                unknown_costs += 1
            else:
                currency = str(record.get("cost_currency") or "unknown")
                costs[currency] = costs.get(currency, 0.0) + float(record["cost"])
        period = f"{start or 'beginning'}..{end or 'today'} (UTC)"
        print(f"LLM usage: {period}")
        print(f"completed requests: {included}")
        print(f"input tokens: {totals['input_tokens']}")
        print(f"output tokens: {totals['output_tokens']}")
        print("known cost: " + (", ".join(
            f"{value:.6f} {currency}" for currency, value in sorted(costs.items())
        ) if costs else "unknown"))
        print(f"requests with unknown cost: {unknown_costs}")
        return 0

    def _cmd_llm_limits(self, args: argparse.Namespace) -> int:
        """Configure daily request and per-request token limits.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: configure daily request and per-request token limits.
        """
        config = LLMConfigStore(args.base_path)
        if args.clear:
            config.clear_limits()
        else:
            config.configure_limits(
                args.max_requests_per_day, args.max_tokens_per_request,
                args.max_cost_per_day, args.currency,
            )
        print("LLM request limits updated.")
        return 0

    def _cmd_llm_pricing(self, args: argparse.Namespace) -> int:
        """Configure user-supplied token prices for one provider/model.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: configure user-supplied token prices for one provider/model.
        """
        LLMConfigStore(args.base_path).configure_pricing(
            args.provider, args.model, args.input_per_million,
            args.output_per_million, args.currency,
        )
        print(f"LLM pricing updated for {args.provider}/{args.model}.")
        return 0

    def _cmd_llm_fallback(self, args: argparse.Namespace) -> int:
        """Explicitly enable or disable provider fallback.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: explicitly enable or disable provider fallback.
        """
        enabled = bool(args.enable) and not bool(args.disable)
        LLMConfigStore(args.base_path).configure_fallback(enabled, args.providers)
        print(f"LLM fallback: {'enabled' if enabled else 'disabled'}")
        return 0

    def _cmd_extract(self, args: argparse.Namespace) -> int:
        """Extract a paper or researcher notes into a review proposal.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: extract a paper or researcher notes into a review proposal.
        """
        source = args.source.strip().rstrip("/")
        paper_id = source.split("/")[-1]
        service = ExtractionService(self._knowledge_store(args))
        if args.material:
            if args.comments:
                raise SystemExit("--comments cannot be combined with --material")
            proposal_id = service.extract_material(paper_id, args.provider, args.allow_private_external)
        elif args.comments:
            proposal_id = service.extract_comments(paper_id, args.provider, args.allow_private_external)
        else:
            proposal_id = service.extract_paper(paper_id, args.provider, args.allow_private_external)
        print(proposal_id)
        return 0

    def _cmd_analyze_papers(self, args: argparse.Namespace) -> int:
        """Create a cross-paper analysis proposal.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: create a cross-paper analysis proposal.
        """
        proposal_id = CrossPaperAnalyzer(self._knowledge_store(args)).analyze(
            args.paper_ids, args.provider, args.allow_private_external
        )
        print(proposal_id)
        return 0

    def _cmd_hypothesis_status(self, args: argparse.Namespace) -> int:
        """Change hypothesis lifecycle state with explicit interpretation for terminal states.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: change hypothesis lifecycle state with explicit interpretation for terminal states.
        """
        HypothesisManager(self._knowledge_store(args)).set_status(
            args.hypothesis_id, args.status, args.interpretation
        )
        print(f"{args.hypothesis_id}: {args.status}")
        return 0

    def _cmd_hypothesis_link_run(self, args: argparse.Namespace) -> int:
        """Link an existing ReMgu run to a hypothesis without copying metrics.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: link an existing ReMgu run to a hypothesis without copying metrics.
        """
        HypothesisManager(self._knowledge_store(args)).link_run(
            args.hypothesis_id, args.run_id, args.annotation
        )
        print(f"{args.hypothesis_id} -> {args.run_id}")
        return 0

    def _cmd_hypothesis_link_result(self, args: argparse.Namespace) -> int:
        """Link an existing Result entity to a hypothesis.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: link an existing Result entity to a hypothesis.
        """
        HypothesisManager(self._knowledge_store(args)).link_result(
            args.hypothesis_id, args.result_id
        )
        print(f"{args.hypothesis_id} -> {args.result_id}")
        return 0

    def _cmd_knowledge_migrate(self, args: argparse.Namespace) -> int:
        """Preview schema migrations by default; apply only with --apply.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: preview schema migrations by default; apply only with --apply.
        """
        import yaml
        report = SchemaMigrator().migrate_store(self._knowledge_store(args), dry_run=not args.apply)
        print(yaml.safe_dump(report, allow_unicode=True, sort_keys=False))
        return 1 if report["errors"] else 0

    def _cmd_papers_attach_pdf(self, args: argparse.Namespace) -> int:
        """Attach a PDF and optionally extract page-labelled text when pypdf is installed.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: attach a PDF and optionally extract page-labelled text when pypdf is installed.
        """
        result = PaperAttachmentManager(self._knowledge_store(args)).attach_pdf(
            args.paper_id, args.input, args.extract_text
        )
        import yaml
        print(yaml.safe_dump(result, allow_unicode=True, sort_keys=False))
        return 0

    def _cmd_telegram_import(self, args: argparse.Namespace) -> int:
        """Convert Telegram Desktop export messages into private proposals.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: convert Telegram Desktop export messages into private proposals.
        """
        ids = TelegramExportImporter(self._knowledge_store(args)).import_json(args.input, args.chat)
        print("\\n".join(ids) if ids else "No text messages found.")
        return 0

    def _cmd_exchange_export(self, args: argparse.Namespace) -> int:
        """Export knowledge together with an existing experimental archive.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: export knowledge together with an existing experimental archive.
        """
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
        """Preview or import a verified research exchange bundle.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: preview or import a verified research exchange bundle.
        """
        import yaml
        plan = ResearchExchange(self._knowledge_store(args)).import_bundle(args.input, dry_run=args.dry_run)
        print(yaml.safe_dump(plan, allow_unicode=True, sort_keys=False))
        return 0

    def _snapshot_for_export(self, args: argparse.Namespace):
        """Build an export snapshot with descriptions enabled unless explicitly disabled.
        
                Example descriptions are enabled by default. Pass ``--no-describe-examples``
                to opt out. The provider import syntax is ``package.module:ProviderClass``.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            The result produced by this operation: build an export snapshot with descriptions enabled unless explicitly disabled..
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
        
        Returns:
            int: The int produced by this operation: publish the current research snapshot as a standalone Markdown file.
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
        
        Returns:
            int: The int produced by this operation: publish the current research snapshot as a fully static HTML site.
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
        
        Returns:
            int: The int produced by this operation: print execution and review state of the active run.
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
        """Run a simulation and write its JSON result.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: run a simulation and write its JSON result.
        """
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
        """Create a self-contained HTML report from a saved simulation result.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: create a self-contained HTML report from a saved simulation result.
        """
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
        """Serve saved experiment state with best-effort live resource sampling.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: serve saved experiment state with best-effort live resource sampling.
        """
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

    @staticmethod
    def _version() -> str:
        """Read the installed distribution version, with a source-tree fallback.
        
        Returns:
            str: The str produced by this operation: read the installed distribution version, with a source-tree fallback.
        """
        try:
            return importlib.metadata.version("remgu")
        except importlib.metadata.PackageNotFoundError:
            metadata = Path(__file__).resolve().parents[2] / "pyproject.toml"
            try:
                content = metadata.read_text(encoding="utf-8")
                match = re.search(r'''^version\s*=\s*["']([^"']+)["']''', content, re.MULTILINE)
                return match.group(1) if match else "unknown (package metadata unavailable)"
            except OSError:
                return "unknown (package metadata unavailable)"

    def _cmd_draft_reply(self, args: argparse.Namespace) -> int:
        """Generate and persist an editable, never-sent Discussion reply draft.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: generate and persist an editable, never-sent Discussion reply draft.
        """
        from remgu.knowledge.draft_reply import DraftReplyService
        paper_ids = [value.strip() for value in args.with_papers.split(",") if value.strip()]
        draft = DraftReplyService(args.base_path).create(
            args.from_discussion, paper_ids=paper_ids, output_format=args.format,
            language=args.language, style=args.style, provider_name=args.provider,
            allow_private_external=args.allow_private_external,
        )
        print(f'Draft: {draft["id"]}')
        print(f'File: {draft["markdown_path"]}')
        print("The draft was saved for review and was not sent.")
        return 0

    def _add_material_options(self, parser: argparse.ArgumentParser) -> None:
        """Register options shared by the short and compatibility add commands.

        Args:
            parser: Argument parser that receives the material options.

        Returns:
            None: No value is returned; the parser is configured in place.
        """
        parser.add_argument("--title", help="Publication title (optional when an identifier or URL is supplied)")
        parser.add_argument("--id")
        parser.add_argument("--text")
        parser.add_argument("--doi", help="DOI or DOI URL")
        parser.add_argument("--arxiv", help="arXiv ID or arXiv URL")
        parser.add_argument("--url", help="Publisher page, repository page or direct PDF URL")
        parser.add_argument("--year", type=int)
        parser.add_argument("--author", action="append", default=[])
        parser.add_argument("--visibility", choices=("private", "shared", "public"), default="private")

    def _cmd_research_add(self, args: argparse.Namespace) -> int:
        """Normalize the short add syntax and delegate to material registration.

        Args:
            args: Parsed command-line arguments.

        Returns:
            int: Exit status returned by the material registration command.
        """
        material_types = {"paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"}
        source = args.source
        material_type = args.material_type
        if source in material_types:
            material_type = source
            source = args.extra_source
        elif args.extra_source:
            raise SystemExit("Use 'research add <URL>' or 'research add <type> <URL>'")
        args.type = material_type
        if source:
            if args.url:
                raise SystemExit("Provide the source URL either positionally or with --url, not both")
            args.url = source
        args.source = None
        return self._cmd_discovery_add(args)

    def _report_ingestion_progress(self, message: str) -> None:
        """Print ingestion progress to stderr while keeping stdout machine-readable.

        Args:
            message: Human-readable processing-stage message.

        Returns:
            None: No value is returned; the message is written to standard error.
        """
        print(message, file=sys.stderr)

    def _cmd_discovery_add(self, args: argparse.Namespace) -> int:
        """Cmd discovery add.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery add.
        """
        positional_source = getattr(args, "source", None)
        if positional_source:
            if args.url:
                raise SystemExit("Provide the source URL either positionally or with --url, not both")
            args.url = positional_source
        manager = ResearchMaterialManager(args.base_path)
        if args.type != "paper":
            if not args.title:
                raise SystemExit("--title is required for non-paper materials")
            item = manager.register(args.type, args.title, material_id=args.id, text=args.text,
                                    doi=args.doi, url=args.url, year=args.year,
                                    authors=args.author, visibility=args.visibility)
            print(item["id"])
            return 0
        if not any((args.title, args.doi, args.arxiv, args.url)):
            raise SystemExit("For a paper provide a URL/identifier or --title, --doi, --arxiv or --url")
        try:
            metadata = PaperMetadataResolver().resolve(
                title=args.title, doi=args.doi, arxiv_id=args.arxiv, url=args.url,
                authors=args.author or None, year=args.year, text=args.text,
                progress=self._report_ingestion_progress,
            )
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        provenance = {
            "source": "external_url" if metadata.get("url") else "manual",
            "method": "metadata_resolution" if any((args.doi, args.arxiv, args.url)) else "manual",
            "detected_source_type": metadata.get("source_type"),
            "abstract": metadata.get("abstract"),
            "journal": metadata.get("journal"),
            "metadata_fetch_error": metadata.get("fetch_error"),
            "doi_resolution_method": metadata.get("doi_source"),
            "original_url": args.url,
            "full_text_source_url": metadata.get("text_source_url"),
            "representation_errors": metadata.get("representation_errors", []),
        }
        self._report_ingestion_progress("[5/5] Saving the paper record and its source representations...")
        item = manager.register(
            "paper", metadata["title"], material_id=args.id, text=metadata.get("text"),
            doi=metadata.get("doi"), url=metadata.get("url"), year=metadata.get("year"),
            authors=metadata.get("authors"), source_ids=metadata.get("source_ids"),
            abstract=metadata.get("abstract"), representation_type=metadata.get("representation_type", "url"),
            source="metadata_resolution" if any((args.doi, args.arxiv, args.url)) else "manual",
            provenance=provenance, visibility=args.visibility,
        )
        for representation in metadata.get("additional_representations", []):
            item = manager.add_representation(item["id"], representation["url"], representation["type"])
        print(item["id"])
        self._report_ingestion_progress(
            f"DOI: {metadata['doi']}" if metadata.get("doi")
            else "DOI: not found in source metadata or verified registries"
        )
        if metadata.get("fetch_error"):
            print(f"WARNING: metadata/full text could not be fetched; source URL was saved: {metadata['fetch_error']}")
        if metadata.get("representation_errors"):
            for error in metadata["representation_errors"]:
                print(f"WARNING: alternate representation could not be extracted: {error}")
        if not metadata.get("fetch_error") and not args.title and metadata["title"] and metadata["title"] in {args.url, args.doi, args.arxiv}:
            print("WARNING: metadata title could not be determined; a source-based fallback title was saved.")
        return 0

    def _cmd_discovery_list(self, args: argparse.Namespace) -> int:
        """Cmd discovery list.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery list.
        """
        items = ResearchMaterialManager(args.base_path).list(args.type)
        for item in items:
            print(f'{item["id"]} | {item["type"]} | {item.get("year") or "n.d."} | {item["title"]}')
        if not items:
            print("materials: none")
        return 0

    def _cmd_discovery_attach(self, args: argparse.Namespace) -> int:
        """Cmd discovery attach.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery attach.
        """
        item = ResearchMaterialManager(args.base_path).add_representation(
            args.material_id, args.source, args.representation_type)
        print(f'{item["id"]} | representations={len(item.get("representations", []))}')
        return 0

    def _cmd_discovery_import_bibliography(self, args: argparse.Namespace) -> int:
        """Cmd discovery import bibliography.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery import bibliography.
        """
        manager = ResearchMaterialManager(args.base_path)
        records = BibliographyImporter.parse(args.input)
        for record in records:
            manager.register("paper", record["title"], authors=record["authors"],
                             year=record["year"], doi=record["doi"], url=record["url"],
                             source="bibliography_import",
                             provenance={"external_record_id": record.get("external_record_id"),
                                         "abstract": record.get("abstract"),
                                         "review_status": "accepted"})
        print(f"Imported or matched {len(records)} publication record(s)")
        return 0

    def _cmd_discovery_search_datasets(self, args: argparse.Namespace) -> int:
        """Cmd discovery search datasets.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery search datasets.
        """
        import json
        result = DatasetSearch().search(args.query, providers=tuple(args.provider or DatasetSearch.PROVIDERS))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    def _cmd_discovery_search_openreview(self, args: argparse.Namespace) -> int:
        """Cmd discovery search openreview.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery search openreview.
        """
        import json
        result = OpenReviewAdapter().search(args.query, venue=args.venue, year=args.year, status=args.status)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    def _cmd_discovery_decide(self, args: argparse.Namespace) -> int:
        """Cmd discovery decide.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery decide.
        """
        result = SearchSessionManager(args.base_path).decide(
            args.session_id, args.candidate_id, args.decision, note=args.note,
            target_material_id=args.target_material)
        print(f'{args.candidate_id}: {result["action"]}')
        if result.get("material_id"):
            print(f'  material: {result["material_id"]}')
        return 0

    def _cmd_discovery_assess(self, args: argparse.Namespace) -> int:
        """Cmd discovery assess.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery assess.
        """
        result = ExpertAssessmentManager(args.base_path).create(args.subject_id, args.author, args.rating,
            args.rationale, context=args.context)
        print(result["id"])
        return 0

    def _cmd_discovery_search(self, args: argparse.Namespace) -> int:
        """Cmd discovery search.
        
        Args:
            args: args value used by this operation.
        
        Returns:
            int: The int produced by this operation: cmd discovery search.
        """
        session = PublicationSearch(args.base_path, timeout=args.timeout).search(
            args.query, providers=tuple(args.provider or ("openalex", "crossref", "semantic_scholar")))
        print(f'Session: {session["id"]}')
        for provider, status in session["provider_status"].items():
            print(f'  {provider}: {status["status"]}' +
                  (f' ({status.get("count", 0)} results)' if status["status"] == "success" else
                   f' — {status.get("error", "")}'))
        for index, paper in enumerate(session["results"], 1):
            print(f'{index}. {paper.get("title")} ({paper.get("year") or "n.d."}) '
                  f'[{", ".join(paper.get("sources", []))}] score={paper.get("relevance_score")}')
            if paper.get("doi"):
                print(f'   DOI: {paper["doi"]}')
        print("External results are candidates; register them explicitly before adding to canonical knowledge.")
        return 0

    def _cmd_previous(self, args: argparse.Namespace) -> int:
        """Print recent runs in chronological order.
        
        Args:
            args: Parsed ``previous`` command arguments, including ``limit``.
        
        Returns:
            int: The int produced by this operation: print recent runs in chronological order.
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
        
        Returns:
            datetime | None: The datetime | None produced by this operation: parse a persisted ISO timestamp for CLI deserialization.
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
        
        Returns:
            None: No value is returned; the method performs the operation described above.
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

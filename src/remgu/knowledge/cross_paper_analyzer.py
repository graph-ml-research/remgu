# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Cross-paper LLM analysis that stores all findings as review proposals."""
from __future__ import annotations
from typing import Any
import yaml
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_search import KnowledgeSearch
from remgu.knowledge.extraction_service import ExtractionService


class CrossPaperAnalyzer:
    """Compare two or more papers using bounded ontology context and proposal review."""

    def __init__(self, store: KnowledgeStore, extraction: ExtractionService | None = None) -> None:
        """Bind analysis to the canonical store and shared extraction pipeline.
        
        Args:
            store: Persistence store used by the component.
            extraction: extraction value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store
        self.extraction = extraction or ExtractionService(store)

    def analyze(self, paper_ids: list[str], provider_name: str | None = None,
                allow_private_external: bool = False) -> str:
        """Ask an LLM to identify similarities, differences and hypotheses as a proposal.
        
        Args:
            paper_ids: paper ids value used by this operation.
            provider_name: provider name value used by this operation. Optional; defaults to the configured value.
            allow_private_external: allow private external value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: ask an LLM to identify similarities, differences and hypotheses as a proposal.
        """
        if len(paper_ids) < 2:
            raise ValueError("Cross-paper analysis requires at least two paper IDs")
        papers = []
        for paper_id in paper_ids:
            paper = self.store.get("paper", paper_id)
            if paper is None:
                raise KeyError(f"Paper not found: {paper_id}")
            papers.append(paper)
        provider_name = self.extraction._provider_for_task("relation_analysis", provider_name)
        provider_settings = self.extraction.config.get_provider(provider_name)
        for paper in papers:
            self.extraction._check_privacy(
                paper, self.extraction._is_local_provider(provider_settings), allow_private_external
            )
        query = " ".join(str(paper.get("title", "")) + " " + str(paper.get("abstract", "")) for paper in papers)
        include_private = self.extraction._is_local_provider(provider_settings) or allow_private_external
        context = KnowledgeSearch(self.store).context(query, limit=30, include_private=include_private)
        if not include_private:
            papers = [{key: value for key, value in paper.items()
                       if key != "comments" or not isinstance(value, str)}
                      for paper in papers]
        context_private = any(
            item.get("visibility") == "private"
            for group in context.values() for item in group
        )
        source_private = (
            any(paper.get("visibility") == "private" for paper in papers)
            or (include_private and any(paper.get("notes_visibility", "private") == "private" for paper in papers))
            or context_private
        )
        prompt = (
            "Compare the supplied research papers. Return ONLY JSON with arrays concepts, methods, "
            "relations, ideas, claims and schema_extensions plus summary and differences. Identify shared "
            "concepts, methodological differences, contradictions, alternatives and possible combinations. "
            "Do not invent unsupported claims. Every proposed relation must have source, predicate, target. "
            "All output is a proposal for human review; do not imply canonical changes.\n"
            f"PAPERS:\n{yaml.safe_dump(papers, allow_unicode=True, sort_keys=False)[:30000]}\n"
            f"ONTOLOGY CONTEXT:\n{yaml.safe_dump(context, allow_unicode=True, sort_keys=False)[:15000]}\n"
            'JSON shape: {"concepts":[],"methods":[],"relations":[],"ideas":[],"claims":[],'
            '"schema_extensions":[],"summary":"","differences":[]}'
        )
        return self.extraction._execute_proposal(
            "relation_analysis", provider_name, prompt,
            {"source_type": "cross_paper_analysis", "paper_ids": paper_ids,
             "private": source_private}
        )

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""LLM synthesis of paper-level ideas and cross-paper research connections."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
import yaml

from remgu.knowledge.knowledge_search import KnowledgeSearch
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from remgu.knowledge.extraction_service import ExtractionService


class PaperSynthesisService:
    """Create cached, source-grounded summaries and ranked ideas for a paper."""

    def __init__(self, store: KnowledgeStore, extraction: ExtractionService | None = None) -> None:
        """Bind synthesis to the workspace store and configured LLM pipeline.

        Args:
            store: Canonical workspace knowledge store.
            extraction: Existing extraction service, when already available.

        Returns:
            None: Initializes the synthesis dependencies.
        """
        self.store = store
        self.extraction = extraction or ExtractionService(store)
        self.config = self.extraction.config
        self.queue = LLMRequestQueue(store.base_path)
        self.runner = self.extraction.runner
        self.root = store.base_path / "knowledge" / "synthesis"

    def get(self, paper_id: str) -> dict[str, Any] | None:
        """Load a previously generated synthesis without calling an LLM.

        Args:
            paper_id: Stable paper identifier.

        Returns:
            dict[str, Any] | None: Cached synthesis, or None when absent.
        """
        path = self._path(paper_id)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None

    def generate(self, paper_id: str, provider_name: str | None = None,
                 allow_private_external: bool = False, force: bool = False) -> dict[str, Any]:
        """Generate and persist a structured synthesis using the configured LLM.

        Args:
            paper_id: Stable paper identifier.
            provider_name: Optional configured provider override.
            allow_private_external: Explicit permission to send private source data externally.
            force: Regenerate even when a synthesis for the same source revision exists.

        Returns:
            dict[str, Any]: Validated synthesis, provenance, and source fingerprint.
        """
        paper = self.store.get("paper", paper_id)
        if paper is None:
            from remgu.knowledge.research_material_manager import ResearchMaterialManager
            paper = ResearchMaterialManager(self.store.base_path).get(paper_id)
        if paper is None or paper.get("type") != "paper":
            raise KeyError(f"Paper not found: {paper_id}")
        path = self._path(paper_id)
        article_text = self._article_text(paper_id, paper)
        proposals = self._paper_proposals(paper_id)
        related = self._related_context(paper, article_text)
        source_payload = {"paper": paper, "article_text": article_text[:60000],
                          "analysis_proposals": proposals, "related_workspace_knowledge": related}
        fingerprint = hashlib.sha256(json.dumps(
            source_payload, ensure_ascii=False, sort_keys=True, default=str
        ).encode("utf-8")).hexdigest()
        cached = self.get(paper_id)
        if cached and cached.get("source_fingerprint") == fingerprint and not force:
            return cached
        provider_name = self.extraction._provider_for_task("paper_synthesis", provider_name)
        if not provider_name:
            raise ValueError("No LLM provider is configured; run 'research llm configure' first")
        settings = self.config.get_provider(provider_name)
        local = self.extraction._is_local_provider(settings)
        private = paper.get("visibility", "shared") == "private"
        self.extraction._check_privacy({"visibility": "private" if private else "shared"}, local,
                                       allow_private_external)
        prompt = self._prompt(source_payload)
        generation = settings.get("generation", {}) or {}
        request_id = self.queue.enqueue(
            provider_name, str(settings["model"]), "paper_synthesis",
            {"prompt": prompt, "temperature": generation.get("temperature", 0.0),
             "max_tokens": min(int(generation.get("max_tokens", 6000)), 9000),
             "structured": True, "private": bool(private)},
        )
        response = self.runner.run_one(request_id)
        data = self.extraction.parse_response(response)
        synthesis = self._validate(data)
        synthesis.update({
            "paper_id": paper_id,
            "source_fingerprint": fingerprint,
            "generated_at": self.store._now(),
            "provider": provider_name,
            "model": str(settings["model"]),
            "request_id": request_id,
            "epistemic_note": "LLM synthesis and interpretation; not a verbatim statement of the paper authors.",
        })
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(synthesis, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)
        return synthesis

    def _path(self, paper_id: str) -> Path:
        """Return a safe synthesis path for a paper identifier.

        Args:
            paper_id: Stable paper identifier.

        Returns:
            Path: JSON cache path under the workspace knowledge directory.
        """
        return self.root / f"{self.store.safe_id(paper_id)}.json"

    def _article_text(self, paper_id: str, paper: dict[str, Any]) -> str:
        """Read available full text and append the bibliographic abstract.

        Args:
            paper_id: Stable paper identifier.
            paper: Paper metadata record.

        Returns:
            str: Bounded source text for synthesis.
        """
        paper_path = self.store.entity_path("paper", paper_id)
        attachment = paper_path.parent / "attachments" / "source.txt"
        markdown_path = paper_path.with_name("paper.md")
        text = attachment.read_text(encoding="utf-8") if attachment.exists() else str(paper.get("text") or "")
        if not text and markdown_path.exists():
            text = self.extraction._without_researcher_notes(
                markdown_path.read_text(encoding="utf-8")
            )
        abstract = str(paper.get("abstract") or "")
        return (f"TITLE: {paper.get('title', '')}\nABSTRACT: {abstract}\n\n{text}").strip()

    def _paper_proposals(self, paper_id: str) -> list[dict[str, Any]]:
        """Collect structured extraction proposals explicitly linked to this paper.

        Args:
            paper_id: Stable paper identifier.

        Returns:
            list[dict[str, Any]]: Compact proposal payloads without request internals.
        """
        output = []
        for proposal in self.store.list("proposal"):
            source = proposal.get("source") or {}
            linked_id = source.get("paper_id") or source.get("material_id") or proposal.get("paper_id")
            if str(linked_id or "") != paper_id:
                continue
            payload = proposal.get("payload") or {}
            output.append({"title": proposal.get("title"), "status": proposal.get("status"),
                           "summary": payload.get("summary"), "entities": payload.get("entities"),
                           "experiments": payload.get("experiments"),
                           "critical_review": payload.get("critical_review")})
        return output[-5:]

    def _related_context(self, paper: dict[str, Any], article_text: str) -> dict[str, list[dict[str, Any]]]:
        """Retrieve bounded local concepts, papers and relations relevant to the source.

        Args:
            paper: Paper metadata record.
            article_text: Available paper text.

        Returns:
            dict[str, list[dict[str, Any]]]: Ranked local knowledge context.
        """
        query = " ".join([str(paper.get("title", "")), str(paper.get("abstract", "")), article_text[:2500]])
        context = KnowledgeSearch(self.store).context(query, limit=35, max_chars=18000,
                                                       include_private=paper.get("visibility") == "private")
        context.pop("paper", None)
        context["related_papers"] = [
            {key: item.get(key) for key in ("id", "title", "abstract", "year", "authors") if item.get(key) is not None}
            for item in KnowledgeSearch(self.store).search(
                query, limit=12, entity_type="paper", include_private=paper.get("visibility") == "private"
            ) if str(item.get("id")) != str(paper.get("id"))
        ]
        return context

    @staticmethod
    def _prompt(source: dict[str, Any]) -> str:
        """Build instructions that separate author claims from model synthesis.

        Args:
            source: Bounded source material and related knowledge.

        Returns:
            str: Strict JSON synthesis prompt.
        """
        serialized = yaml.safe_dump(source, allow_unicode=True, sort_keys=False)
        return (
            "Act as a careful scientific research analyst. Produce a concise, source-grounded synthesis. "
            "Do not invent datasets, metrics, numerical results, citations, relations, or claims. "
            "Separate what the authors explicitly report from your interpretation. Rank ideas by centrality "
            "to the paper's contribution, not by novelty you cannot verify. Identify methods, datasets, "
            "results, limitations, and connections to the supplied local papers/concepts. "
            "Only assert cross-paper links when the supplied records support them; label uncertain matches. "
            "Analyze the relationships among ALL important concepts in this paper, not only relations already "
            "present in the supplied knowledge graph. Consider functional, causal, architectural, "
            "methodological, mathematical, temporal, and explanatory relationships. Evaluate relevant concept "
            "pairs across the complete concept set; do not force a relation where the source gives no basis. "
            "Never infer a relation from name similarity alone. Preserve isolated key concepts when no relation "
            "is supported. For each proposed relation provide evidence_status (explicit, inferred, candidate), "
            "confidence (0-1), explanation, rationale, source_excerpt (short exact supporting excerpt when "
            "available), and source_kind. Use explicit only when the authors state the relationship directly; "
            "use inferred only when the relationship follows from specific source evidence; use candidate when "
            "there is a plausible, source-grounded hypothesis but insufficient evidence to assert it. "
            "For every important item include source_excerpt (short exact excerpt when available) and source_kind. "
            "For contradictions, provide both statements, paper/source IDs, and explain whether this is a real "
            "contradiction, different settings, or insufficient evidence. If no contradiction is supported, return []. "
            "Return ONLY JSON with keys: key_contribution, executive_summary, ranked_ideas, methods, datasets, "
            "results, limitations, concept_map, cross_paper_connections, contradictions, open_questions. "
            "ranked_ideas items: {title, explanation, importance (1-5), kind, source_excerpt, source_kind}. "
            "concept_map items: {name, type, explanation, importance (1-5), source_excerpt, source_kind, "
            "relations:[{predicate,target,evidence_status,confidence,explanation,rationale,source_excerpt,source_kind}]}. "
            "cross_paper_connections items: {target_paper_id,target_title,connection_type,explanation,evidence,confidence (0-1)}. "
            "contradictions items: {topic,statement_a,source_a,statement_b,source_b,assessment}. "
            "All other section items should be concise objects with title, explanation, and source_excerpt where possible. "
            "Use empty arrays and empty strings for unsupported sections. Keep summary under 180 words.\n\n"
            f"SOURCE MATERIAL:\n{serialized[:90000]}\n\n"
            'JSON example shape: {"key_contribution":"","executive_summary":"","ranked_ideas":[],"methods":[],"datasets":[],"results":[],"limitations":[],"concept_map":[],"cross_paper_connections":[],"contradictions":[],"open_questions":[]}'
        )

    @staticmethod
    def _validate(data: dict[str, Any]) -> dict[str, Any]:
        """Validate and bound the structured synthesis before persistence.

        Args:
            data: Parsed model response.

        Returns:
            dict[str, Any]: Normalized synthesis sections.
        """
        fields = ("ranked_ideas", "methods", "datasets", "results", "limitations",
                  "concept_map", "cross_paper_connections", "contradictions", "open_questions")
        result: dict[str, Any] = {
            "key_contribution": str(data.get("key_contribution") or ""),
            "executive_summary": str(data.get("executive_summary") or ""),
        }
        for field in fields:
            value = data.get(field, [])
            if not isinstance(value, list):
                raise ValueError(f"Synthesis field '{field}' must be an array")
            result[field] = [item for item in value[:40] if isinstance(item, (dict, str))]
        for item in result["ranked_ideas"]:
            if isinstance(item, dict):
                item["importance"] = max(1, min(5, int(item.get("importance", 3))))
        for item in result["concept_map"]:
            if isinstance(item, dict):
                item["importance"] = max(1, min(5, int(item.get("importance", 3))))
                relations = item.get("relations", [])
                normalized_relations = []
                if isinstance(relations, list):
                    for relation in relations[:20]:
                        if not isinstance(relation, dict):
                            continue
                        status = str(relation.get("evidence_status") or relation.get("status") or "candidate").lower()
                        if status not in {"explicit", "inferred", "candidate"}:
                            status = "candidate"
                        try:
                            confidence = max(0.0, min(1.0, float(relation.get("confidence", 0.0))))
                        except (TypeError, ValueError):
                            confidence = 0.0
                        normalized_relations.append({
                            **relation,
                            "evidence_status": status,
                            "confidence": confidence,
                            "predicate": str(relation.get("predicate") or "related to")[:120],
                            "target": str(relation.get("target") or "")[:240],
                            "explanation": str(relation.get("explanation") or "")[:2000],
                            "rationale": str(relation.get("rationale") or "")[:2000],
                            "source_excerpt": str(relation.get("source_excerpt") or "")[:2000],
                            "source_kind": str(relation.get("source_kind") or "")[:80],
                        })
                item["relations"] = normalized_relations
        for item in result["cross_paper_connections"]:
            if isinstance(item, dict):
                try:
                    item["confidence"] = max(0.0, min(1.0, float(item.get("confidence", 0.0))))
                except (TypeError, ValueError):
                    item["confidence"] = 0.0
        return result

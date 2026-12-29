# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""LLM extraction into reviewable proposals; canonical knowledge is never edited here."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
import yaml
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_search import KnowledgeSearch
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from remgu.knowledge.proposal_manager import ProposalManager


class ExtractionService:
    """Extract paper knowledge or researcher comments into validated proposals."""

    ARRAY_FIELDS = ("concepts", "instances", "methods", "algorithms", "architectures",
                    "operators", "formulas", "datasets", "metrics", "claims", "results",
                    "relations", "comments", "ideas", "schema_extensions")

    def __init__(self, store: KnowledgeStore, config: LLMConfigStore | None = None,
                 runner: LLMRequestRunner | None = None) -> None:
        """Bind extraction to the canonical store and durable LLM request queue.
        
        Args:
            store: Persistence store used by the component.
            config: Configuration used by the component. Optional; defaults to the configured value.
            runner: runner value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store
        self.config = config or LLMConfigStore(store.base_path)
        self.queue = LLMRequestQueue(store.base_path)
        self.runner = runner or LLMRequestRunner(store.base_path, self.config)
        self.proposals = ProposalManager(store)

    def extract_material(self, material_id: str, provider_name: str | None = None,
                         allow_private_external: bool = False) -> str:
        """Extract knowledge from a Discussion, Note, Conversation or other material.
        
                All extracted entities are stored as a Proposal and require the existing
                human review workflow before entering canonical knowledge.
        
        Args:
            material_id: material id value used by this operation.
            provider_name: provider name value used by this operation. Optional; defaults to the configured value.
            allow_private_external: allow private external value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: extract knowledge from a Discussion, Note, Conversation or other material.
        """
        from remgu.knowledge.research_discovery import ResearchMaterialManager
        material = ResearchMaterialManager(self.store.base_path).get(material_id)
        if material is None:
            raise KeyError(f"Research material not found: {material_id}")
        material_type = str(material.get("type", "material"))
        if material_type == "paper":
            raise ValueError("Use extract_paper for canonical Paper records")
        text = str(material.get("text") or "")
        if not text.strip():
            raise ValueError(f"Research material has no text to extract: {material_id}")
        provider_name = self._provider_for_task("idea_extraction", provider_name)
        private = material.get("visibility", "private") == "private"
        self._check_privacy(
            {"visibility": "private" if private else material.get("visibility", "shared")},
            self._is_local_provider(self.config.get_provider(provider_name)),
            allow_private_external,
        )
        task = "idea_extraction"
        context = KnowledgeSearch(self.store).context(
            str(material.get("title", "")) + " " + text[:1000], limit=20,
            include_private=self._is_local_provider(self.config.get_provider(provider_name)) or allow_private_external,
        )
        prompt = (
            "Extract structured research knowledge from the following source material. "
            "Preserve its epistemic origin: do not present an LLM interpretation as a paper claim. "
            "Separate comments, ideas, hypotheses, claims and observed results. "
            "Return only JSON with arrays concepts, methods, algorithms, architectures, datasets, "
            "metrics, claims, results, comments, ideas and relations. Include source excerpts "
            "where possible.\n\n"
            f"SOURCE TYPE: {material_type}\nTITLE: {material.get('title', '')}\n"
            f"SOURCE TEXT:\n{text}\n\nRELATED LOCAL KNOWLEDGE:\n"
            f"{yaml.safe_dump(context, allow_unicode=True, sort_keys=False)}"
        )
        return self._execute_proposal(
            task, provider_name, prompt,
            {"material_id": material_id, "source_type": material_type,
             "source_title": material.get("title"), "private": private},
        )

    def extract_paper(self, paper_id: str, provider_name: str | None = None,
                      allow_private_external: bool = False) -> str:
        """Extract claims, methods, formulas and relations from a paper into a proposal.
        
        Args:
            paper_id: Identifier of the publication.
            provider_name: provider name value used by this operation. Optional; defaults to the configured value.
            allow_private_external: allow private external value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: extract claims, methods, formulas and relations from a paper into a proposal.
        """
        paper = self.store.get("paper", paper_id)
        discovery_material = False
        if paper is None:
            # Discovery papers live in a separate file-backed catalog but are analyzable too.
            from remgu.knowledge.research_discovery import ResearchMaterialManager
            paper = ResearchMaterialManager(self.store.base_path).get(paper_id)
            discovery_material = paper is not None and paper.get("type") == "paper"
        if paper is None:
            raise KeyError(f"Paper not found: {paper_id}")
        provider_name = self._provider_for_task("paper_extraction", provider_name)
        self._check_privacy(paper, self._is_local_provider(self.config.get_provider(provider_name)), allow_private_external)
        paper_path = self.store.entity_path("paper", paper_id)
        markdown_path = paper_path.with_name("paper.md")
        markdown_text = markdown_path.read_text(encoding="utf-8") if markdown_path.exists() else ""
        markdown_text = self._without_researcher_notes(markdown_text)
        extracted_pdf_text = paper_path.parent / "attachments" / "source.txt"
        if extracted_pdf_text.exists():
            article_text = extracted_pdf_text.read_text(encoding="utf-8")
        elif str(paper.get("text") or "").strip():
            # Full text extracted by PaperMetadataResolver from PDF/HTML URL ingestion.
            article_text = str(paper.get("text") or "").strip()
        else:
            article_text = markdown_text
        if not article_text.strip():
            raise ValueError(
                f"Paper {paper_id} has no extractable full text. Add a PDF/HTML representation "
                "or provide article text before running paper extraction."
            )
        provider_settings = self.config.get_provider(provider_name)
        include_private = self._is_local_provider(provider_settings) or allow_private_external
        context = KnowledgeSearch(self.store).context(
            " ".join(str(paper.get(key, "")) for key in ("title", "abstract", "topic")),
            limit=20, include_private=include_private,
        )
        context_private = any(
            item.get("visibility") == "private"
            for group in context.values() for item in group
        )
        prompt = self._paper_prompt(paper, article_text, context)
        return self._execute_proposal("paper_extraction", provider_name, prompt,
                                      {"paper_id": paper_id,
                                       "source_type": "research_discovery_paper" if discovery_material else "paper",
                                       "private": paper.get("visibility") == "private" or context_private})

    def extract_comments(self, paper_id: str, provider_name: str | None = None,
                         allow_private_external: bool = False) -> str:
        """Extract researcher comments and ideas separately from a paper's Markdown notes.
        
        Args:
            paper_id: Identifier of the publication.
            provider_name: provider name value used by this operation. Optional; defaults to the configured value.
            allow_private_external: allow private external value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: extract researcher comments and ideas separately from a paper's Markdown notes.
        """
        paper = self.store.get("paper", paper_id)
        if paper is None:
            raise KeyError(f"Paper not found: {paper_id}")
        provider_name = self._provider_for_task("idea_extraction", provider_name)
        notes_visibility = paper.get("notes_visibility", "private")
        private = paper.get("visibility") == "private" or notes_visibility == "private"
        effective_visibility = "private" if private else notes_visibility
        self._check_privacy(
            {"visibility": effective_visibility},
            self._is_local_provider(self.config.get_provider(provider_name)),
            allow_private_external,
        )
        notes_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
        if not notes_path.exists():
            raise FileNotFoundError(f"Researcher notes not found: {notes_path}")
        notes = self._researcher_notes(notes_path.read_text(encoding="utf-8"))
        if not notes.strip():
            raise ValueError("The paper has no researcher notes to extract")
        prompt = self._comments_prompt(paper, notes)
        return self._execute_proposal("idea_extraction", provider_name, prompt,
                                      {"paper_id": paper_id, "source_type": "researcher_notes",
                                       "private": private})

    def _execute_proposal(self, task: str, provider_name: str, prompt: str,
                          source: dict[str, Any]) -> str:
        """Persist request, execute it, parse JSON and create a proposal.
        
        Args:
            task: task value used by this operation.
            provider_name: provider name value used by this operation.
            prompt: prompt value used by this operation.
            source: source value used by this operation.
        
        Returns:
            str: The str produced by this operation: persist request, execute it, parse JSON and create a proposal.
        """
        settings = self.config.get_provider(provider_name)
        generation = settings.get("generation", {}) or {}
        request_id = self.queue.enqueue(provider_name, str(settings["model"]), task,
                                         {"prompt": prompt, "temperature": generation.get("temperature", 0.0),
                                          "max_tokens": generation.get("max_tokens", 6000),
                                          "structured": True, "private": bool(source.get("private"))})
        response = self.runner.run_one(request_id)
        try:
            data = self.parse_response(response)
            payload = self._normalize_payload(data, source)
            proposal_id = self.proposals.create({
                "source": source,
                "provider": {"name": provider_name, "model": settings["model"]},
                "request_id": request_id,
                "response_file": str((self.store.base_path / "knowledge" / "llm" / "responses" / f"{request_id}.txt")),
                "payload": payload,
                "status": "proposed",
            })
            return proposal_id
        except Exception as exc:
            record = self.queue.get(request_id)
            response_file = record.get("response_file") if record else None
            self.queue.update_status(
                request_id, "failed",
                error=f"Extraction response could not be validated or stored: {exc}",
                response_file=response_file,
            )
            raise

    @staticmethod
    def parse_response(response: str) -> dict[str, Any]:
        """Parse a JSON object from a model response, including fenced JSON.
        
        Args:
            response: Response returned by the provider.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: parse a JSON object from a model response, including fenced JSON.
        """
        text = response.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[-1]
            if text.endswith("```"):
                text = text[:-3]
        decoder = json.JSONDecoder()
        for index, character in enumerate(text):
            if character == "{":
                try:
                    value, _ = decoder.raw_decode(text[index:])
                    if isinstance(value, dict):
                        return value
                except json.JSONDecodeError:
                    continue
        raise ValueError("LLM response does not contain a valid JSON object; raw response was preserved")

    def _normalize_payload(self, data: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
        """Normalize model output into typed, provenance-bearing, independently reviewable entities.
        
        Args:
            data: Input data used by the operation.
            source: source value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: normalize model output into typed, provenance-bearing, independently reviewable entities.
        """
        payload: dict[str, Any] = {"entities": [], "schema_extensions": [], "existing_refs": {}}
        for field in self.ARRAY_FIELDS:
            values = data.get(field, [])
            if field in {"ideas", "comments"} and source.get("source_type") in {"paper", "research_discovery_paper"}:
                if values:
                    raise ValueError(f"Paper extraction must not classify article content as researcher {field}")
                continue
            if field == "concepts" and isinstance(values, dict):
                existing = values.get("existing", [])
                if existing:
                    payload["existing_refs"]["concepts"] = existing
                values = values.get("proposed", [])
            if values is None:
                values = []
            if not isinstance(values, list):
                raise ValueError(f"Invalid extraction JSON: {field} must be an array")
            if field == "schema_extensions":
                payload[field] = values
                continue
            entity_type = field[:-1] if field.endswith("s") else field
            if field == "architectures":
                entity_type = "architecture"
            if field == "algorithms":
                entity_type = "algorithm"
            if field == "instances":
                entity_type = "instance"
            if field == "formulas":
                entity_type = "formula"
            if field == "metrics":
                entity_type = "metric"
            if field == "claims":
                entity_type = "claim"
            if field == "relations":
                entity_type = "relation"
            if field == "ideas":
                entity_type = "idea"
            if field == "comments":
                entity_type = "comment"
            if field == "results":
                entity_type = "result"
            for index, raw in enumerate(values, start=1):
                if not isinstance(raw, dict):
                    raise ValueError(f"Invalid extraction JSON: each {field} item must be an object")
                entity = dict(raw)
                entity["type"] = entity_type
                if not entity.get("id"):
                    import hashlib
                    identity = str(source.get("paper_id") or source.get("material_id") or source.get("source_id") or source.get("paper_ids") or "source")
                    label = str(entity.get("name", entity.get("text", entity_type)))
                    digest = hashlib.sha256(f"{identity}:{entity_type}:{index}:{label}".encode()).hexdigest()[:12]
                    entity["id"] = f"candidate-{entity_type}-{digest}"
                from datetime import datetime, timezone
                timestamp = datetime.now(timezone.utc).isoformat()
                entity.setdefault("schema_version", 2)
                entity.setdefault("aliases", [])
                entity.setdefault("created_at", timestamp)
                entity.setdefault("updated_at", timestamp)
                entity.setdefault("visibility", "shared" if entity_type not in {"idea", "comment"} else "private")
                provenance = dict(entity.get("provenance") or {})
                provenance.update({"source_type": source.get("source_type"),
                                   "source_id": source.get("paper_id") or source.get("material_id") or source.get("source_id"),
                                   "created_by": "llm", "review_status": "unreviewed"})
                entity["provenance"] = provenance
                if entity_type == "claim" and source.get("paper_id"):
                    entity.setdefault("paper_id", source.get("paper_id"))
                if entity_type in {"idea", "comment"} and source.get("source_type") == "researcher_notes":
                    entity.setdefault("author_id", None)
                payload["entities"].append(entity)
        structured_fields = (
            "metadata", "short_explanation", "summary", "key_formulas", "experiments",
            "critical_review", "interpretations", "limitations", "analysis_status", "evidence",
        )
        for key in structured_fields:
            if key in data:
                payload[key] = data[key]
        if "experiments" in payload and not isinstance(payload["experiments"], list):
            raise ValueError("Invalid extraction JSON: experiments must be an array")
        if "key_formulas" in payload and not isinstance(payload["key_formulas"], list):
            raise ValueError("Invalid extraction JSON: key_formulas must be an array")
        if "critical_review" in payload and not isinstance(payload["critical_review"], dict):
            raise ValueError("Invalid extraction JSON: critical_review must be an object")
        return payload

    def _provider_for_task(self, task: str, provider_name: str | None) -> str:
        """Resolve task-specific provider configuration before the default provider.
        
        Args:
            task: task value used by this operation.
            provider_name: provider name value used by this operation.
        
        Returns:
            str: The str produced by this operation: resolve task-specific provider configuration before the default provider.
        """
        config = self.config.read_config()
        task_settings = config.get("tasks", {}).get(task, {})
        if isinstance(task_settings, str):
            selected = task_settings
        elif isinstance(task_settings, dict):
            selected = task_settings.get("provider")
        else:
            selected = None
        return provider_name or selected or str(config.get("default_provider") or "")

    @staticmethod
    def _is_local_provider(settings: dict[str, Any]) -> bool:
        """Treat only loopback-hosted Ollama endpoints as local for privacy decisions.
        
        Args:
            settings: settings value used by this operation.
        
        Returns:
            bool: The bool produced by this operation: treat only loopback-hosted Ollama endpoints as local for privacy decisions.
        """
        from urllib.parse import urlparse
        if settings.get("type") != "ollama":
            return False
        host = urlparse(str(settings.get("base_url") or "http://localhost:11434")).hostname
        return host in {"localhost", "127.0.0.1", "::1"}

    @staticmethod
    def _check_privacy(source: dict[str, Any], is_local: bool,
                       allow_private_external: bool) -> None:
        """Block sending private source material to external LLMs without consent.
        
        Args:
            source: source value used by this operation.
            is_local: is local value used by this operation.
            allow_private_external: allow private external value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if source.get("visibility") == "private" and not is_local and not allow_private_external:
            raise PermissionError("Private material is not sent to an external LLM without explicit permission")

    def _paper_prompt(self, paper: dict[str, Any], markdown: str, context: dict[str, Any]) -> str:
        """Build the single-pass prompt for a complete, evidence-grounded paper review.

        Args:
            paper: Bibliographic metadata and author-provided abstract.
            markdown: Available full text of the scientific paper.
            context: Relevant canonical ontology records for entity linking.

        Returns:
            str: Bounded prompt requesting one complete JSON analysis.
        """
        compact_context = yaml.safe_dump(context, allow_unicode=True, sort_keys=False)[:12000]
        paper_metadata = dict(paper)
        if paper.get("notes_visibility", "private") == "private":
            paper_metadata.pop("comments", None)
            paper_metadata.pop("researcher_comments", None)
        metadata_text = yaml.safe_dump(paper_metadata, allow_unicode=True, sort_keys=False)[:10000]
        article_text = markdown[:200000]
        return (
            "You are analyzing one scientific paper for a research knowledge system. "
            "Return exactly one valid JSON object and no Markdown fences. This is one complete pass: "
            "do not ask for or require a second model call. Never invent absent information. "
            "Use null, empty arrays, or not_reported when the paper does not provide a value.\n\n"
            "EPISTEMIC RULES: claims are statements made by the authors; results are measurements "
            "reported by the authors; interpretations are your reasoned reading; critical_review is "
            "your critique. Keep these categories separate. Never turn article content into researcher "
            "comments or ideas. Do not call an author-reported result independently proven. "
            "Attach evidence to important claims, formulas, numeric results and critique: section, "
            "page, table/figure, and a short exact excerpt when available.\n\n"
            "ANALYSIS SECTIONS:\n"
            "1. metadata: title, authors, year, venue, DOI/URL and author_abstract (copy the supplied "
            "abstract faithfully; do not rewrite it as a model summary).\n"
            "2. short_explanation: technically accurate explanation in 3–6 sentences; include topic, "
            "problem, research goal and the central idea.\n"
            "3. summary: object with context_and_problem, key_idea, method, architecture, formalism, "
            "and conclusions. Explain inputs, stages, operations, outputs, notation and assumptions.\n"
            "4. key_formulas: usually 3–5 central formulas only when present. For each provide original "
            "LaTeX/text, variables, meaning, intuition, role in the method and evidence. Do not invent formulas.\n"
            "5. experiments: one record per reported experiment/table where possible. Include experiment_id, "
            "task, dataset, metric, method, baseline, baseline_value, proposed_value, reported_delta, "
            "conditions, ablation and evidence. Preserve exact values and units. Do not calculate a "
            "percentage improvement unless direction and comparison are unambiguous. Mark any computed "
            "difference as calculated, not author-reported.\n"
            "6. critical_review: object with contribution, novelty, assumptions, author_limitations, "
            "model_limitations, failure_modes, core_idea_vs_tricks, reproducibility, open_questions "
            "and future_directions. Distinguish author-stated limitations from your own analysis; "
            "do not manufacture negative criticism when evidence is insufficient.\n"
            "7. interpretations: model conclusions that are not explicit author claims.\n"
            "8. entities: arrays concepts, instances, methods, algorithms, architectures, operators, "
            "formulas, datasets, metrics, claims, results and relations. Use ontology IDs when a match "
            "is clear; otherwise use temporary IDs. Relations require source, predicate and target. "
            "A claim should include text and source evidence when known.\n"
            "9. schema_extensions: suggestions only; never assume they are accepted.\n\n"
            "For each major section set analysis_status to complete, partial, not_reported or failed. "
            "Do not create comments or ideas arrays: those belong to researcher-authored notes. "
            "Use compact but informative prose.\n\n"
            f"PAPER METADATA AND AUTHOR ABSTRACT:\n{metadata_text}\n\n"
            f"PAPER FULL TEXT (available excerpt, maximum 200,000 characters):\n{article_text}\n\n"
            f"RELEVANT ONTOLOGY CONTEXT:\n{compact_context}\n\n"
            'JSON shape: {"metadata":{},"short_explanation":"",'
            '"summary":{"context_and_problem":"","key_idea":"","method":"",'
            '"architecture":"","formalism":"","conclusions":""},'
            '"key_formulas":[],"experiments":[],"critical_review":{},'
            '"interpretations":[],"analysis_status":{},"concepts":[],"instances":[],'
            '"methods":[],"algorithms":[],"architectures":[],"operators":[],"formulas":[],'
            '"datasets":[],"metrics":[],"claims":[],"results":[],"relations":[],"schema_extensions":[]} '
        )

    @staticmethod
    def _comments_prompt(paper: dict[str, Any], notes: str) -> str:
        """Build a prompt that distinguishes observations from actionable research ideas.
        
        Args:
            paper: Publication record being processed.
            notes: notes value used by this operation.
        
        Returns:
            str: The str produced by this operation: build a prompt that distinguishes observations from actionable research ideas.
        """
        return (
            "Classify the researcher's notes. Return ONLY a JSON object with arrays comments and ideas. "
            "A comment is an observation or question; an idea proposes an actionable research direction. "
            "Do not automatically convert any item into a hypothesis. Preserve uncertainty and source wording. "
            f"Paper: {paper.get('id')} — {paper.get('title')}\nNOTES:\n{notes[:20000]}\n"
            'JSON shape: {"comments":[],"ideas":[]}'
        )

    @staticmethod
    def _without_researcher_notes(markdown: str) -> str:
        """Remove the researcher-owned notes section from article text.
        
        Args:
            markdown: markdown value used by this operation.
        
        Returns:
            str: The str produced by this operation: remove the researcher-owned notes section from article text.
        """
        markers = ("## Researcher notes", "## Мои комментарии", "## Мои заметки")
        positions = [markdown.find(marker) for marker in markers if markdown.find(marker) >= 0]
        return markdown[:min(positions)] if positions else markdown

    @staticmethod
    def _researcher_notes(markdown: str) -> str:
        """Extract text below the first recognized researcher-notes heading.
        
        Args:
            markdown: markdown value used by this operation.
        
        Returns:
            str: The str produced by this operation: extract text below the first recognized researcher-notes heading.
        """
        markers = ("## Researcher notes", "## Мои комментарии", "## Мои заметки")
        positions = [(markdown.find(marker), marker) for marker in markers if markdown.find(marker) >= 0]
        if not positions:
            return ""
        position, marker = min(positions)
        return markdown[position + len(marker):].strip()

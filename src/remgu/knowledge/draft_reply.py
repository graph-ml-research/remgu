# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Prepare editable reply drafts from research discussions and selected papers."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any
import yaml

from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner
from remgu.knowledge.research_discovery import ResearchMaterialManager


class DraftReplyService:
    """Create a persistent draft; this service never sends messages."""

    FORMATS = {"reply": "a reply in the discussion", "email": "an email", "message": "a short message"}

    def __init__(self, base_path: str | Path = ".research",
                 config: LLMConfigStore | None = None,
                 runner: LLMRequestRunner | None = None) -> None:
        """Init.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
            config: Configuration used by the component. Optional; defaults to the configured value.
            runner: runner value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.config = config or LLMConfigStore(self.base_path)
        self.queue = LLMRequestQueue(self.base_path)
        self.runner = runner or LLMRequestRunner(self.base_path, self.config)
        self.materials = ResearchMaterialManager(self.base_path)
        self.store = KnowledgeStore(self.base_path)
        self.root = self.base_path / "discovery" / "drafts"

    @staticmethod
    def _local_provider(settings: dict[str, Any]) -> bool:
        """Local provider.
        
        Args:
            settings: settings value used by this operation.
        
        Returns:
            bool: The bool produced by this operation: local provider.
        """
        from urllib.parse import urlparse
        if settings.get("type") != "ollama":
            return False
        return urlparse(str(settings.get("base_url") or "http://localhost:11434")).hostname in {
            "localhost", "127.0.0.1", "::1"
        }

    @staticmethod
    def _read_paper_text(store: KnowledgeStore, paper: dict[str, Any]) -> str:
        """Read available article text, excluding researcher-only notes.
        
        Args:
            store: Persistence store used by the component.
            paper: Publication record being processed.
        
        Returns:
            str: The str produced by this operation: read available article text, excluding researcher-only notes.
        """
        path = store.entity_path("paper", str(paper["id"]))
        markdown = path.with_name("paper.md")
        parts = []
        if markdown.is_file():
            content = markdown.read_text(encoding="utf-8")
            marker = "<!-- RESEARCHER NOTES -->"
            if marker in content:
                content = content.split(marker, 1)[0]
            parts.append(content)
        extracted = path.parent / "attachments" / "source.txt"
        if extracted.is_file():
            parts.append(extracted.read_text(encoding="utf-8"))
        return "\n\n".join(parts)

    def _paper_context(self, paper_id: str) -> tuple[dict[str, Any], str]:
        """Paper context.
        
        Args:
            paper_id: Identifier of the publication.
        
        Returns:
            tuple[dict[str, Any], str]: The tuple[dict[str, Any], str] produced by this operation: paper context.
        """
        paper = self.store.get("paper", paper_id)
        if paper is not None:
            metadata = {key: paper.get(key) for key in ("id", "title", "authors", "year", "doi", "url", "abstract", "visibility")}
            text = self._read_paper_text(self.store, paper)
            return metadata, text
        material = self.materials.get(paper_id)
        if material is not None and material.get("type") == "paper":
            metadata = {key: material.get(key) for key in ("id", "title", "authors", "year", "doi", "url", "visibility")}
            return metadata, str(material.get("text") or "")
        raise KeyError(f"Paper not found in the research knowledge base: {paper_id}")

    def create(self, discussion_id: str, *, paper_ids: list[str] | None = None,
               output_format: str = "reply", language: str = "Russian",
               style: str = "clear, evidence-based, collegial", provider_name: str | None = None,
               allow_private_external: bool = False) -> dict[str, Any]:
        """Create.
        
        Args:
            discussion_id: discussion id value used by this operation.
            paper_ids: paper ids value used by this operation.
            output_format: output format value used by this operation.
            language: language value used by this operation.
            style: style value used by this operation.
            provider_name: provider name value used by this operation.
            allow_private_external: allow private external value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: create.
        """
        if output_format not in self.FORMATS:
            raise ValueError(f"Unsupported draft format: {output_format}")
        discussion = self.materials.get(discussion_id)
        if discussion is None or discussion.get("type") != "discussion":
            raise KeyError(f"Discussion not found: {discussion_id}")
        discussion_text = str(discussion.get("text") or "").strip()
        if not discussion_text:
            raise ValueError(f"Discussion has no text: {discussion_id}")

        papers: list[dict[str, Any]] = []
        private = discussion.get("visibility", "private") == "private"
        for paper_id in paper_ids or []:
            metadata, text = self._paper_context(paper_id)
            private = private or metadata.get("visibility", "private") == "private"
            papers.append({"metadata": metadata, "text": text[:24000]})

        provider = provider_name or self.config.read_config().get("default_provider")
        settings = self.config.get_provider(provider)
        if private and not self._local_provider(settings) and not allow_private_external:
            raise PermissionError("Private discussion or paper content cannot be sent to an external LLM without --allow-private-external")

        source_sections = []
        for index, paper in enumerate(papers, 1):
            meta = paper["metadata"]
            citation = f'{meta.get("title") or meta.get("id")} ({meta.get("year") or "year not stated"})'
            if meta.get("doi"):
                citation += f' DOI: {meta["doi"]}'
            source_sections.append(f"PAPER {index}: {citation}\nABSTRACT: {meta.get('abstract') or 'Not available'}\nTEXT:\n{paper['text'] or 'Full text not available; use metadata only.'}")

        papers_text = "\n\n".join(source_sections) if source_sections else "No papers selected."
        prompt = (
            "Prepare a draft based on the source discussion and selected research papers. "
            "Do not invent facts, quotations, citations, page numbers, or results. "
            "Distinguish statements supported by supplied paper material from interpretation, "
            "uncertainty, and proposed hypotheses. If a paper's full text is unavailable, "
            "do not attribute detailed claims to it based only on its title. Preserve the "
            "participants' positions and answer the actual points raised. Use concise source "
            "references in the text where supported. Return only the draft text.\n\n"
            f"OUTPUT TYPE: {self.FORMATS[output_format]}\nLANGUAGE: {language}\nSTYLE: {style}\n\n"
            f"DISCUSSION TITLE: {discussion.get('title', discussion_id)}\n"
            f"DISCUSSION:\n{discussion_text[:30000]}\n\n"
            f"SELECTED PAPERS:\n{papers_text}"
        )
        generation = settings.get("generation", {}) or {}
        request_id = self.queue.enqueue(
            str(provider), str(settings["model"]), "discussion_reply_draft",
            {"prompt": prompt, "temperature": generation.get("temperature", 0.2),
             "max_tokens": generation.get("max_tokens", 3000), "structured": False,
             "private": private},
        )
        response = self.runner.run_one(request_id).strip()
        if not response:
            raise RuntimeError(f"LLM returned an empty draft; request preserved as {request_id}")

        self.root.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        digest = sha256(f"{discussion_id}:{request_id}:{timestamp}".encode()).hexdigest()[:10]
        draft_id = f"draft-reply-{digest}"
        markdown_path = self.root / f"{draft_id}.md"
        metadata_path = self.root / f"{draft_id}.yaml"
        markdown_path.write_text(response.rstrip() + "\n", encoding="utf-8")
        record = {
            "id": draft_id, "type": "discussion_reply_draft", "status": "draft",
            "discussion_id": discussion_id, "paper_ids": list(paper_ids or []),
            "format": output_format, "language": language, "style": style,
            "provider": provider, "model": settings["model"], "request_id": request_id,
            "created_at": timestamp, "markdown_path": str(markdown_path),
            "metadata_path": str(metadata_path), "sent": False,
            "provenance": {"discussion_id": discussion_id, "paper_ids": list(paper_ids or [])},
        }
        metadata_path.write_text(yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return record

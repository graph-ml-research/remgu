# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Optional PDF attachment handling for paper records."""
from __future__ import annotations
import importlib.util
import shutil
from pathlib import Path
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class PaperAttachmentManager:
    """Attach source PDFs and optionally extract page-aware text when pypdf is installed."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind attachment operations to a canonical knowledge store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def attach_pdf(self, paper_id: str, source: str | Path, extract_text: bool = False) -> dict[str, Any]:
        """Copy a PDF into the paper attachment directory without changing the source file.
        
        Args:
            paper_id: Identifier of the publication.
            source: source value used by this operation.
            extract_text: extract text value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: copy a PDF into the paper attachment directory without changing the source file.
        """
        paper = self.store.get("paper", paper_id)
        if paper is None:
            raise KeyError(f"Paper not found: {paper_id}")
        source_path = Path(source)
        if not source_path.is_file() or source_path.suffix.casefold() != ".pdf":
            raise ValueError("Attachment must be an existing PDF file")
        if source_path.stat().st_size > 100 * 1024 * 1024:
            raise ValueError("PDF attachment exceeds the 100 MB size limit")
        with source_path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise ValueError("Attachment does not have a valid PDF header")
        destination_dir = self.store.entity_path("paper", paper_id).parent / "attachments"
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / "source.pdf"
        if destination.exists():
            raise FileExistsError(f"Paper already has an attachment: {destination}")
        shutil.copy2(source_path, destination)
        result: dict[str, Any] = {
            "path": str(destination.relative_to(self.store.base_path)),
            "source_name": source_path.name, "text_extracted": False,
        }
        if extract_text:
            if importlib.util.find_spec("pypdf") is None:
                result["warning"] = "PDF text extraction requires the optional 'pypdf' package"
            else:
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(str(destination))
                    pages = []
                    total_chars = 0
                    for page_number, page in enumerate(reader.pages, start=1):
                        page_text = page.extract_text() or ""
                        total_chars += len(page_text)
                        if total_chars > 20_000_000:
                            raise ValueError("Extracted PDF text exceeds the 20-million-character limit")
                        pages.append(f"## Page {page_number}\n\n{page_text}")
                    text_path = destination_dir / "source.txt"
                    text_path.write_text("\n\n".join(pages), encoding="utf-8")
                    result["text_path"] = str(text_path.relative_to(self.store.base_path))
                    result["text_extracted"] = True
                except Exception:
                    destination.unlink(missing_ok=True)
                    raise
        paper.setdefault("attachments", []).append(result)
        self.store.save(paper, overwrite=True)
        return result

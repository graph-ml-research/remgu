# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from typing import Any


class CitationService:
    """Normalize incoming/outgoing citations and shared references from provider data."""

    def build_graph(self, paper_id: str, incoming: list[dict[str, Any]] | None = None,
                    outgoing: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Build graph.
        
        Args:
            paper_id: Identifier of the publication.
            incoming: incoming value used by this operation. Optional; defaults to the configured value.
            outgoing: outgoing value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: build graph.
        """
        nodes: dict[str, dict[str, Any]] = {paper_id: {"id": paper_id}}; edges = []
        for direction, records in (("cited_by", incoming or []), ("references", outgoing or [])):
            for record in records:
                rid = str(record.get("id") or record.get("doi") or record.get("title") or "").strip()
                if not rid: continue
                nodes[rid] = dict(record, id=rid)
                edges.append({"source": rid if direction == "cited_by" else paper_id,
                              "target": paper_id if direction == "cited_by" else rid, "type": direction})
        return {"root": paper_id, "nodes": list(nodes.values()), "edges": edges}

    def shared_references(self, first: list[str], second: list[str]) -> list[str]:
        """Shared references.
        
        Args:
            first: first value used by this operation.
            second: second value used by this operation.
        
        Returns:
            list[str]: The list[str] produced by this operation: shared references.
        """
        return sorted(set(first) & set(second))

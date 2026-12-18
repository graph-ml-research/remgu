# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from typing import Any

class CitationService:
    """Normalize incoming/outgoing citations and shared references from provider data."""
    def build_graph(self, paper_id: str, incoming: list[dict[str, Any]] | None = None,
                    outgoing: list[dict[str, Any]] | None = None) -> dict[str, Any]:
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
        return sorted(set(first) & set(second))

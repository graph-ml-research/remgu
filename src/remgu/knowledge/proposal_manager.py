# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Human-reviewed proposals for changes to canonical knowledge."""
from __future__ import annotations
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class ProposalManager:
    """Create, inspect, accept and reject proposals without auto-mutating ontology."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind proposal operations to the canonical store."""
        self.store = store

    def create(self, proposal: dict[str, Any]) -> str:
        """Persist a proposal with proposed status."""
        data = dict(proposal)
        data.setdefault("id", f"proposal-{len(self.store.list('proposal')) + 1:03d}")
        data["type"] = "proposal"
        data.setdefault("status", "proposed")
        self.store.save(data)
        return str(data["id"])

    def edit(self, proposal_id: str, payload: dict[str, Any]) -> None:
        """Replace a proposal payload after explicit researcher editing."""
        proposal = self.store.get("proposal", proposal_id)
        if proposal is None:
            raise KeyError(f"Proposal not found: {proposal_id}")
        proposal["payload"] = dict(payload)
        proposal["status"] = "modified"
        self.store.save(proposal, overwrite=True)

    def review(self, proposal_id: str, decision: str, edited: dict[str, Any] | None = None,
               replace_existing: bool = False) -> None:
        """Accept or reject a proposal; replacement of existing entities requires explicit opt-in."""
        proposal = self.store.get("proposal", proposal_id)
        if proposal is None:
            raise KeyError(f"Proposal not found: {proposal_id}")
        if decision not in {"accept", "reject"}:
            raise ValueError("Decision must be accept or reject")
        if decision == "accept":
            payload = edited if edited is not None else proposal.get("payload")
            if not isinstance(payload, dict):
                raise ValueError("Proposal has no entity payload to accept")
            existing = self.store.get(str(payload.get("type", "")), str(payload.get("id", "")))
            if existing is not None and not replace_existing:
                raise FileExistsError("Proposal targets an existing entity; pass replace_existing=True after review")
            self.store.save(payload, overwrite=replace_existing)
        proposal["status"] = "accepted" if decision == "accept" else "rejected"
        self.store.save(proposal, overwrite=True)

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Evidence-linked hypothesis proposals from heterogeneous materials."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid


class MultiMaterialHypothesisBuilder:
    """Build and persist reviewable hypotheses derived from heterogeneous materials."""

    ALLOWED = {"paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment", "dataset"}

    def build(self, hypothesis: str, materials: list[dict[str, Any]], *, reasoning: str,
              limitations: list[str] | None = None) -> dict[str, Any]:
        if not hypothesis.strip() or not reasoning.strip():
            raise ValueError("hypothesis and reasoning are required")
        if not materials:
            raise ValueError("at least one source material is required")
        sources = []
        for material in materials:
            if material.get("type") not in self.ALLOWED or not material.get("id"):
                raise ValueError("Each source must have a supported type and id")
            sources.append({"material_id": material["id"], "material_type": material["type"],
                            "title": material.get("title"), "role": material.get("role", "evidence")})
        now = datetime.now(timezone.utc).isoformat()
        return {"id": "hypothesis-" + str(uuid.uuid4()), "type": "hypothesis_proposal",
                "hypothesis": hypothesis, "sources": sources, "reasoning": reasoning,
                "limitations": limitations or [], "review_status": "pending_review", "created_at": now}

    def persist(self, proposal: dict[str, Any], proposal_manager: Any, *,
                proposal_id: str | None = None) -> str:
        """Save a built hypothesis through ProposalManager for its normal review lifecycle."""
        if proposal.get("type") != "hypothesis_proposal" or not proposal.get("sources"):
            raise ValueError("Expected a non-empty hypothesis proposal from build()")
        now = datetime.now(timezone.utc).isoformat()
        entity = {"id": proposal_id or proposal["id"], "type": "hypothesis",
                  "text": proposal["hypothesis"], "status": "proposed",
                  "created_at": now, "updated_at": now, "schema_version": 2,
                  "aliases": [], "visibility": "private",
                  "provenance": {"created_by": "multi_material_hypothesis_builder",
                                 "review_status": "unreviewed", "sources": proposal["sources"],
                                 "reasoning": proposal["reasoning"],
                                 "limitations": proposal.get("limitations", [])}}
        return proposal_manager.create({"payload": {"entities": [entity]},
                                        "source_workflow": "research_discovery",
                                        "source_materials": proposal["sources"]})

    def build_and_persist(self, hypothesis: str, materials: list[dict[str, Any]], *,
                          reasoning: str, proposal_manager: Any,
                          limitations: list[str] | None = None) -> tuple[dict[str, Any], str]:
        proposal = self.build(hypothesis, materials, reasoning=reasoning, limitations=limitations)
        return proposal, self.persist(proposal, proposal_manager)

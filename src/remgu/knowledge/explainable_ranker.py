# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from typing import Any


class ExplainableRanker:
    """Rank candidate papers and return a transparent factor breakdown."""

    def rank(self, candidates: list[dict[str, Any]], query_terms: list[str], *, origin_ids: set[str] | None = None) -> list[dict[str, Any]]:
        """Rank.
        
        Args:
            candidates: candidates value used by this operation.
            query_terms: query terms value used by this operation.
            origin_ids: origin ids value used by this operation.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: rank.
        """
        terms = {term.casefold() for term in query_terms if term.strip()}; ranked = []
        for candidate in candidates:
            title=(candidate.get("title") or "").casefold(); abstract=(candidate.get("abstract") or "").casefold()
            title_match=sum(term in title for term in terms); abstract_match=sum(term in abstract for term in terms)
            full_text=bool(candidate.get("full_text_available"))
            proximity=bool(origin_ids and set(candidate.get("related_to", [])) & origin_ids)
            user_score=float(candidate.get("user_rating") or 0)
            factors={"title_match":title_match*3.0,"abstract_match":abstract_match,"full_text":1.0 if full_text else 0.0,
                     "proximity_to_origin":2.0 if proximity else 0.0,"user_rating":max(0.0,min(5.0,user_score))*0.4}
            item=dict(candidate); item["ranking_score"]=round(sum(factors.values()),3); item["ranking_factors"]=factors
            item["ranking_explanation"]="; ".join(f"{key}={value:g}" for key,value in factors.items() if value)
            ranked.append(item)
        return sorted(ranked,key=lambda x:(-x["ranking_score"],(x.get("title") or "").casefold()))

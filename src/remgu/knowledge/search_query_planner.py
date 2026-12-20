# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations


class SearchQueryPlanner:
    """Expand a research question into focused, reproducible provider queries."""

    def plan(self, hypothesis: str, *, concepts: list[str] | None = None, methods: list[str] | None = None) -> list[str]:
        """Plan.
        
        Args:
            hypothesis: Research hypothesis to process.
            concepts: concepts value used by this operation.
            methods: methods value used by this operation.
        
        Returns:
            list[str]: The list[str] produced by this operation: plan.
        """
        if not hypothesis.strip():
            raise ValueError("hypothesis must not be empty")
        terms = [x.strip() for x in (concepts or []) + (methods or []) if x.strip()]
        queries = [hypothesis.strip()]
        if terms:
            queries.append(" ".join([hypothesis.strip(), *terms]))
            queries.extend(f'"{term}"' for term in terms)
        return list(dict.fromkeys(queries))

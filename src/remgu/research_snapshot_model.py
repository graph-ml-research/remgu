"""In-memory research snapshot used by analysis and publication layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from datetime import datetime

from typing import Any

from remgu.example.example_provider import ExampleProvider

from remgu.consistency import ConsistencyIssue

from .research_snapshot_summary import ResearchSnapshotSummary
from .research_snapshot_run import ResearchSnapshotRun


@dataclass
class ResearchSnapshot:
    """Non-persistable derived representation of the current research history."""

    summary: ResearchSnapshotSummary
    """Aggregate execution and review counts."""
    runs: list[ResearchSnapshotRun]
    """Derived views of persisted runs."""
    relations: list[dict[str, str]] = field(default_factory=list)
    """Relations derived only from existing motivation references."""
    metrics: list[dict[str, Any]] = field(default_factory=list)
    """Flattened metric rows with their run identifiers."""
    samples: list[dict[str, Any]] = field(default_factory=list)
    """Flattened compact samples with their run identifiers."""
    findings: list[ConsistencyIssue] = field(default_factory=list)
    """Consistency findings produced by the read-only checker."""
    summary_text: str = ""
    """Short human-readable description of the snapshot."""

    @property
    def ok(self) -> bool:
        """Return whether consistency analysis found no issues.
        
        Returns:
            bool: Whether consistency analysis found no issues.
        """
        return not self.findings

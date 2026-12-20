"""In-memory research snapshot used by analysis and publication layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from datetime import datetime

from typing import Any

from remgu.example.example_provider import ExampleProvider

from remgu.consistency import ConsistencyIssue


@dataclass
class ResearchSnapshotSummary:
    """Aggregate execution and review counts for a research snapshot."""

    total_runs: int = 0
    """Total number of persisted runs."""
    completed: int = 0
    """Number of completed runs."""
    failed: int = 0
    """Number of failed runs."""
    aborted: int = 0
    """Number of aborted runs."""
    running: int = 0
    """Number of running runs."""
    reviewed: int = 0
    """Number of reviewed runs."""
    needs_review: int = 0
    """Number of runs awaiting review."""

"""In-memory research snapshot used by analysis and publication layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from datetime import datetime

from typing import Any

from remgu.example.example_provider import ExampleProvider

from remgu.consistency import ConsistencyIssue


@dataclass
class ResearchSnapshotRun:
    """Derived publication view of one persisted research run."""

    run_id: str
    """Persistent run identifier."""
    hypothesis: str
    """Research hypothesis."""
    motivation: dict[str, Any]
    """Existing motivation data, including an optional reference."""
    execution_status: str
    """Persisted execution lifecycle status."""
    review_status: str
    """Persisted review status."""
    started_at: datetime | None
    """Execution start timestamp, when available."""
    finished_at: datetime | None
    """Execution finish timestamp, when available."""
    conclusion: str | None
    """Existing review conclusion, when available."""
    next_step: str | None
    """Existing review next step, when available."""
    params: dict[str, Any] | None = None
    """Effective parameters loaded from params.yaml, when the file exists."""
    metrics: list[dict[str, Any]] = field(default_factory=list)
    """Metric rows loaded from metrics.csv, when the file exists."""
    samples: list[dict[str, Any]] = field(default_factory=list)
    """Compact diagnostic sample records loaded from samples.jsonl."""

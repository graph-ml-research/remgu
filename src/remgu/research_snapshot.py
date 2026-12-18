"""In-memory research snapshot used by analysis and publication layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from datetime import datetime

from typing import Any

from remgu.example.example_provider import ExampleProvider

from remgu.consistency import ConsistencyIssue

from .research_snapshot_summary import ResearchSnapshotSummary
from .research_snapshot_run import ResearchSnapshotRun
from .research_snapshot_model import ResearchSnapshot
from .research_snapshot_builder import ResearchSnapshotBuilder

__all__ = ['ResearchSnapshotSummary', 'ResearchSnapshotRun', 'ResearchSnapshot', 'ResearchSnapshotBuilder']

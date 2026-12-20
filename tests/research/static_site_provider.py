from __future__ import annotations
import hashlib
import tempfile
import unittest
from pathlib import Path
from remgu import ConsistencyIssue, Experiment, ResearchSnapshotBuilder, StaticSiteAdapter
from remgu.models import Motivation


class Provider:
            def describe(self, example_id: str) -> str:
                return f"Graph node {example_id}: high-degree user"

            def get(self, example_id: str):
                return {"id": example_id}

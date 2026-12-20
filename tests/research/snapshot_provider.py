from __future__ import annotations
import hashlib
import tempfile
import unittest
from pathlib import Path
from remgu import Experiment, ResearchSnapshotBuilder
from remgu.models import Motivation
from remgu.publication import MarkdownAdapter


class Provider:
            def describe(self, example_id: str) -> str:
                return f"User-item interaction for {example_id}"

            def get(self, example_id: str):
                return {"id": example_id}

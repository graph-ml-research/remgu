from __future__ import annotations
import hashlib
import tempfile
import unittest
from pathlib import Path
from remgu import Experiment, ResearchSnapshotBuilder
from remgu.models import Motivation
from remgu.publication import MarkdownAdapter


class EmptyProvider:
            def describe(self, example_id: str) -> str:
                return "  "

            def get(self, example_id: str):
                return {"id": example_id}

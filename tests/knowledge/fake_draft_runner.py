import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml
from remgu import DraftReplyService, ResearchMaterialManager


class FakeRunner:
        def run_one(self, request_id): return "A carefully qualified draft with source references."

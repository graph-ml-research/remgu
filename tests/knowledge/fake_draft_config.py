import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml
from remgu import DraftReplyService, ResearchMaterialManager


class FakeConfig:
        def __init__(self, provider_type="ollama"):
            self.provider_type = provider_type

        def read_config(self): return {"default_provider": "local" if self.provider_type == "ollama" else "remote"}

        def get_provider(self, name=None):
            return {"type": self.provider_type, "base_url": "http://localhost:11434", "model": "test-model", "generation": {}}

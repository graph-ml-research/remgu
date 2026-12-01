# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for local LLM settings and secret isolation."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge import LLMConfigStore


class TestLLMConfigStore(unittest.TestCase):
    """Ensure API keys are stored outside the project tree."""
    def test_secret_is_not_in_project_config(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(Path(directory) / ".research", Path(directory) / "user-config")
            config.configure("provider", "https://example.test/v1", "model", "top-secret")
            self.assertNotIn("top-secret", config.config_path.read_text(encoding="utf-8"))
            self.assertEqual(config.get_key("provider"), "top-secret")
            self.assertEqual(config.secret_path.stat().st_mode & 0o777, 0o600)

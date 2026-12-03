# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for provider configuration and local secret handling."""
import tempfile
import unittest
from pathlib import Path
from remgu.knowledge.llm_config_store import LLMConfigStore


class TestLLMConfigStore(unittest.TestCase):
    """Ensure keys are outside the project config and task routing is persisted."""

    def test_key_is_separate_from_project_yaml(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user-config")
            config.configure("deepseek", "", "model-x", "secret-value", "deepseek",
                             tasks={"paper_extraction": "deepseek"})
            project_text = config.config_path.read_text(encoding="utf-8")
            self.assertNotIn("secret-value", project_text)
            self.assertEqual(config.get_key("deepseek"), "secret-value")
            self.assertEqual(config.read_config()["tasks"]["paper_extraction"], "deepseek")
            self.assertTrue(config.secret_permissions_secure())

    def test_request_limits_are_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user-config")
            with self.assertRaises(ValueError):
                config.configure_limits(max_requests_per_day=0)

    def test_updating_one_limit_preserves_the_other_limits(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user")
            config.configure_limits(max_cost_per_day=3.0, cost_currency="EUR")
            config.configure_limits(max_requests_per_day=12)
            limits = config.read_config()["limits"]
            self.assertEqual(limits["max_cost_per_day"], 3.0)
            self.assertEqual(limits["cost_currency"], "EUR")
            self.assertEqual(limits["max_requests_per_day"], 12)
            config.clear_limits()
            self.assertEqual(config.read_config()["limits"], {})

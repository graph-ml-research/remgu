# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for provider configuration and local secret handling."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from remgu.knowledge.llm_config_store import LLMConfigStore


class TestLLMConfigStore(unittest.TestCase):
    """Ensure keys are outside the project config and task routing is persisted."""

    def test_key_is_separate_from_project_yaml(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user-config")
            config.configure("deepseek", "", "model-x", "secret-value", "deepseek",
                tasks={"paper_extraction": "deepseek"}
            )
            project_text = config.config_path.read_text(encoding="utf-8")
            self.assertNotIn("secret-value", project_text)

            # Проверяем непосредственно пользовательское хранилище.
            self.assertEqual(config.get_stored_key("deepseek"),"secret-value")

            # Изолируем тест от внешнего окружения.
            with patch.dict("os.environ", {"DEEPSEEK_API_KEY": ""}):
                self.assertEqual(config.get_key("deepseek"),"secret-value")

            self.assertEqual(config.read_config()["tasks"]["paper_extraction"],"deepseek")
            self.assertTrue(config.secret_permissions_secure())


    def test_environment_key_takes_precedence_over_stored_key(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user-config")
            config.configure("deepseek", "", "model-x", "stored-secret", "deepseek")
            with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "environment-secret"}):
                self.assertEqual(config.get_environment_key_name("deepseek"), "DEEPSEEK_API_KEY")
                self.assertEqual(config.get_environment_key("deepseek"), "environment-secret")
                self.assertEqual(config.get_key("deepseek"), "environment-secret")
                self.assertEqual(config.get_stored_key("deepseek"), "stored-secret")

    def test_provider_environment_variable_names_cover_supported_providers(self):
        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": "gigachat-secret", "GEMINI_API_KEY": "gemini-secret"}):
            config = LLMConfigStore()
            self.assertEqual(config.get_key("gigachat"), "gigachat-secret")
            self.assertEqual(config.get_key("gemini"), "gemini-secret")

    def test_environment_key_can_be_selected_by_adapter_type_for_custom_provider_name(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, Path(directory) / "user-config")
            config.configure("my-ds", "https://api.deepseek.com", "deepseek-chat", provider_type="deepseek")
            with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "adapter-key"}):
                self.assertEqual(config.get_provider("my-ds")["api_key"], "adapter-key")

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

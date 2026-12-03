# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for durable request execution, recovery and explicit fallback."""
import tempfile
import unittest
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.llm_request_runner import LLMRequestRunner


class FakeProvider:
    """Provider fake returning configured output or raising an error."""

    def __init__(self, response):
        self.response = response

    def generate(self, prompt, temperature=0.0, max_tokens=4000):
        """Return output or raise the configured failure."""
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def generate_structured(self, prompt, temperature=0.0, max_tokens=4000):
        """Return structured output through the same deterministic fake."""
        return self.generate(prompt, temperature, max_tokens)


class FakeFactory:
    """Provider factory fake recording provider selections."""

    def __init__(self, outputs):
        self.outputs = outputs
        self.created = []

    def create(self, settings):
        """Create a fake provider for a configured provider name."""
        name = settings["name"]
        self.created.append(name)
        return FakeProvider(self.outputs[name])


class TestLLMRequestRunner(unittest.TestCase):
    """Check queue recovery, explicit fallback and output persistence."""

    def test_run_one_persists_response_and_provider_used(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("local", "m", "extract", {"prompt": "hello", "structured": True})
            runner = LLMRequestRunner(directory, config, FakeFactory({"local": '{"ok": true}'}))
            self.assertEqual(runner.run_one(request_id), '{"ok": true}')
            record = queue.get(request_id)
            self.assertEqual(record["status"], "completed")
            self.assertEqual(record["provider_used"], "local")
            self.assertTrue(record["response_file"])

    def test_fallback_is_off_until_explicitly_enabled(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("primary", "https://primary.invalid/v1", "m", "key", "openai_compatible")
            config.configure("backup", "https://backup.invalid/v1", "m", "key2", "openai_compatible")
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("primary", "m", "extract", {"prompt": "hello"})
            factory = FakeFactory({"primary": RuntimeError("temporary error"), "backup": "ok"})
            runner = LLMRequestRunner(directory, config, factory)
            with self.assertRaises(RuntimeError):
                runner.run_one(request_id)
            self.assertEqual(factory.created, ["primary"])
            config.configure_fallback(True, ["backup"])
            retry_id = queue.enqueue("primary", "m", "extract", {"prompt": "hello"})
            self.assertEqual(runner.run_one(retry_id), "ok")
            self.assertEqual(factory.created[-2:], ["primary", "backup"])
            self.assertEqual(queue.get(retry_id)["provider_used"], "backup")

    def test_private_request_never_uses_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("primary", "https://primary.invalid/v1", "m", "key", "openai_compatible")
            config.configure("backup", "https://backup.invalid/v1", "m", "key2", "openai_compatible")
            config.configure_fallback(True, ["backup"])
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("primary", "m", "extract",
                                       {"prompt": "private", "private": True})
            factory = FakeFactory({"primary": RuntimeError("temporary"), "backup": "must not run"})
            runner = LLMRequestRunner(directory, config, factory)
            with self.assertRaises(RuntimeError):
                runner.run_one(request_id)
            self.assertEqual(factory.created, ["primary"])

    def test_interrupted_running_request_is_recovered(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("local", "m", "task", {"prompt": "x"})
            queue.update_status(request_id, "running")
            LLMRequestRunner(directory, config, FakeFactory({"local": "ok"}))
            self.assertEqual(queue.get(request_id)["status"], "pending")

    def test_request_limits_move_pending_items_to_waiting_for_quota(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            config.configure_limits(max_requests_per_day=1, max_tokens_per_request=5)
            queue = LLMRequestQueue(directory)
            first = queue.enqueue("local", "m", "task", {"prompt": "x", "max_tokens": 5})
            second = queue.enqueue("local", "m", "task", {"prompt": "x", "max_tokens": 5})
            runner = LLMRequestRunner(directory, config, FakeFactory({"local": "ok"}))
            runner.run_one(first)
            with self.assertRaises(RuntimeError):
                runner.run_one(second)
            self.assertEqual(queue.get(second)["status"], "waiting_for_quota")

    def test_per_request_token_limit_is_enforced_before_network_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            config.configure_limits(max_tokens_per_request=3)
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("local", "m", "task", {"prompt": "x", "max_tokens": 4})
            runner = LLMRequestRunner(directory, config, FakeFactory({"local": "unused"}))
            with self.assertRaises(RuntimeError):
                runner.run_one(request_id)
            self.assertEqual(queue.get(request_id)["attempts"], 0)
            self.assertEqual(queue.get(request_id)["status"], "waiting_for_quota")

    def test_daily_cost_limit_uses_reported_token_usage(self):
        class UsageProvider(FakeProvider):
            """Fake provider exposing token counts."""

            def __init__(self):
                super().__init__("ok")
                self.last_usage = {"prompt_tokens": 1000, "completion_tokens": 1000}

        class UsageFactory:
            """Factory returning a provider with deterministic token usage."""

            def create(self, settings):
                return UsageProvider()

        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            config.configure_pricing("local", "m", 1.0, 1.0, "USD")
            config.configure_limits(max_cost_per_day=0.001, cost_currency="USD")
            queue = LLMRequestQueue(directory)
            first = queue.enqueue("local", "m", "task", {"prompt": "x"})
            second = queue.enqueue("local", "m", "task", {"prompt": "x"})
            runner = LLMRequestRunner(directory, config, UsageFactory())
            runner.run_one(first)
            record = queue.get(first)
            self.assertAlmostEqual(record["cost"], 0.002)
            self.assertEqual(record["cost_currency"], "USD")
            with self.assertRaises(RuntimeError):
                runner.run_one(second)
            self.assertEqual(queue.get(second)["status"], "waiting_for_quota")

    def test_cost_limit_fails_closed_when_pricing_is_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            config = LLMConfigStore(directory, directory + "/user")
            config.configure("local", "http://localhost:11434", "m", provider_type="ollama")
            config.configure_limits(max_cost_per_day=1.0)
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("local", "m", "task", {"prompt": "x"})
            factory = FakeFactory({"local": "should-not-run"})
            runner = LLMRequestRunner(directory, config, factory)
            with self.assertRaises(RuntimeError):
                runner.run_one(request_id)
            self.assertEqual(factory.created, [])
            self.assertEqual(queue.get(request_id)["status"], "waiting_for_quota")

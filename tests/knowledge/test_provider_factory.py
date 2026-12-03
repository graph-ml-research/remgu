# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for provider adapter construction."""
import unittest
from remgu.knowledge.provider_factory import ProviderFactory
from remgu.knowledge.deepseek_provider import DeepSeekProvider
from remgu.knowledge.openai_provider import OpenAIProvider
from remgu.knowledge.mistral_provider import MistralProvider
from remgu.knowledge.perplexity_provider import PerplexityProvider
from remgu.knowledge.ollama_provider import OllamaProvider
from remgu.knowledge.gigachat_provider import GigaChatProvider


class TestProviderFactory(unittest.TestCase):
    """Check all configured provider types map to dedicated adapters."""

    def test_build_supported_adapters(self):
        factory = ProviderFactory()
        cases = [
            ("deepseek", DeepSeekProvider, {}),
            ("openai", OpenAIProvider, {}),
            ("mistral", MistralProvider, {}),
            ("perplexity", PerplexityProvider, {}),
            ("ollama", OllamaProvider, {"base_url": "http://localhost:11434"}),
            ("gigachat", GigaChatProvider, {"api_key": "authorization-key"}),
        ]
        for provider_type, expected, extra in cases:
            settings = {"type": provider_type, "model": "model-x", **extra}
            if provider_type == "gigachat":
                settings["api_key"] = "authorization-key"
            instance = factory.create(settings)
            self.assertIsInstance(instance, expected)

    def test_generic_adapter_requires_endpoint(self):
        with self.assertRaises(ValueError):
            ProviderFactory().create({"type": "openai_compatible", "model": "m"})

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(ValueError):
            ProviderFactory().create({"type": "unknown", "model": "m"})

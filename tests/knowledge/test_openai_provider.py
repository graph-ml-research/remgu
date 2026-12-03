# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for OpenAIProvider endpoint defaults."""
import unittest
from remgu.knowledge.openai_provider import OpenAIProvider


class TestOpenAIProvider(unittest.TestCase):
    """Verify provider-specific endpoint configuration."""

    def test_default_endpoint(self):
        provider = OpenAIProvider(model="model-x", api_key="secret")
        self.assertEqual(provider.base_url, "https://api.openai.com/v1")
        self.assertEqual(provider.model, "model-x")

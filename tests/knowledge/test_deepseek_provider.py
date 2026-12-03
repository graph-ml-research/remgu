# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for DeepSeekProvider endpoint defaults."""
import unittest
from remgu.knowledge.deepseek_provider import DeepSeekProvider


class TestDeepSeekProvider(unittest.TestCase):
    """Verify provider-specific endpoint configuration."""

    def test_default_endpoint(self):
        provider = DeepSeekProvider(model="model-x", api_key="secret")
        self.assertEqual(provider.base_url, "https://api.deepseek.com")
        self.assertEqual(provider.model, "model-x")

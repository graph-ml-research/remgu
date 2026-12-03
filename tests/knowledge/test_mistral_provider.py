# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for MistralProvider endpoint defaults."""
import unittest
from remgu.knowledge.mistral_provider import MistralProvider


class TestMistralProvider(unittest.TestCase):
    """Verify provider-specific endpoint configuration."""

    def test_default_endpoint(self):
        provider = MistralProvider(model="model-x", api_key="secret")
        self.assertEqual(provider.base_url, "https://api.mistral.ai/v1")
        self.assertEqual(provider.model, "model-x")

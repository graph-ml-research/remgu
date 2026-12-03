# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for PerplexityProvider endpoint defaults."""
import unittest
from remgu.knowledge.perplexity_provider import PerplexityProvider


class TestPerplexityProvider(unittest.TestCase):
    """Verify provider-specific endpoint configuration."""

    def test_default_endpoint(self):
        provider = PerplexityProvider(model="model-x", api_key="secret")
        self.assertEqual(provider.base_url, "https://api.perplexity.ai")
        self.assertEqual(provider.model, "model-x")

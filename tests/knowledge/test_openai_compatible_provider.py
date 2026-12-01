# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for the standard-library LLM HTTP adapter."""
import unittest
from unittest.mock import patch, MagicMock
from remgu.knowledge import OpenAICompatibleProvider


class TestOpenAICompatibleProvider(unittest.TestCase):
    """Verify response parsing without real API requests."""
    @patch("remgu.knowledge.openai_compatible_provider.urlopen")
    def test_generate(self, mocked_urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
        mocked_urlopen.return_value = response
        provider = OpenAICompatibleProvider("https://example.test/v1", "model", "secret")
        self.assertEqual(provider.generate("prompt"), "ok")

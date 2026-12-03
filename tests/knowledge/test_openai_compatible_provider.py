# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for generic OpenAI-compatible provider JSON-mode behavior."""
import io
import json
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
from remgu.knowledge.openai_compatible_provider import OpenAICompatibleProvider


class FakeResponse:
    """Minimal context-managed HTTP response."""

    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.data).encode()


class TestOpenAICompatibleProvider(unittest.TestCase):
    """Check structured JSON mode and fallback for endpoints without support."""

    @patch("remgu.knowledge.openai_compatible_provider.urlopen")
    def test_json_mode_fallback(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            HTTPError("https://example.invalid/v1/chat/completions", 400, "bad request", {},
                      io.BytesIO(b'{"error":"response_format json_object unsupported"}')),
            FakeResponse({"choices": [{"message": {"content": '{"ok": true}'}}]}),
        ]
        provider = OpenAICompatibleProvider("https://example.invalid/v1", "model", "secret")
        self.assertEqual(provider.generate_structured("prompt"), '{"ok": true}')
        first = json.loads(mocked_urlopen.call_args_list[0].args[0].data)
        second = json.loads(mocked_urlopen.call_args_list[1].args[0].data)
        self.assertEqual(first["response_format"], {"type": "json_object"})
        self.assertNotIn("response_format", second)

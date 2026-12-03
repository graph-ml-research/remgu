# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for the Ollama chat API adapter."""
import json
import io
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
from remgu.knowledge.ollama_provider import OllamaProvider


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


class TestOllamaProvider(unittest.TestCase):
    """Ensure local chat requests use the Ollama endpoint and JSON format flag."""

    @patch("remgu.knowledge.ollama_provider.urlopen")
    def test_generate_structured(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeResponse({"message": {"content": json.dumps({"concepts": []})}})
        provider = OllamaProvider("http://localhost:11434", "llama3")
        self.assertEqual(provider.generate_structured("Extract"), '{"concepts": []}')
        request = mocked_urlopen.call_args.args[0]
        self.assertTrue(request.full_url.endswith("/api/chat"))
        payload = json.loads(request.data)
        self.assertEqual(payload["format"], "json")

    @patch("remgu.knowledge.ollama_provider.urlopen")
    def test_structured_mode_falls_back_on_older_server(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            HTTPError("http://localhost:11434/api/chat", 400, "bad request", {}, io.BytesIO(b'{"error":"format not supported"}')),
            FakeResponse({"message": {"content": json.dumps({"ok": True})}}),
        ]
        provider = OllamaProvider("http://localhost:11434", "llama3")
        self.assertEqual(provider.generate_structured("Extract"), '{"ok": true}')
        first_payload = json.loads(mocked_urlopen.call_args_list[0].args[0].data)
        second_payload = json.loads(mocked_urlopen.call_args_list[1].args[0].data)
        self.assertEqual(first_payload["format"], "json")
        self.assertNotIn("format", second_payload)

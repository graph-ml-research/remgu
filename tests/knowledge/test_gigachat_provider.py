# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for GigaChat OAuth and chat-completions adapter."""
import json
import unittest
from unittest.mock import patch
from remgu.knowledge.gigachat_provider import GigaChatProvider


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


class TestGigaChatProvider(unittest.TestCase):
    """Check OAuth token acquisition, TLS defaults and chat request authorization."""

    @patch("remgu.knowledge.gigachat_provider.urlopen")
    def test_oauth_then_completion(self, mocked_urlopen):
        mocked_urlopen.side_effect = [
            FakeResponse({"access_token": "access-token", "expires_at": 4102444800000}),
            FakeResponse({"choices": [{"message": {"content": "ok"}}]}),
        ]
        provider = GigaChatProvider("GigaChat", "basic-authorization-key")
        self.assertEqual(provider.generate("hello"), "ok")
        oauth_request = mocked_urlopen.call_args_list[0].args[0]
        chat_request = mocked_urlopen.call_args_list[1].args[0]
        self.assertEqual(oauth_request.get_header("Authorization"), "Basic basic-authorization-key")
        self.assertTrue(any(key.casefold() == "rquid" for key in oauth_request.headers))
        self.assertEqual(chat_request.get_header("Authorization"), "Bearer access-token")
        self.assertTrue(provider.ssl_context.check_hostname)

    def test_rejects_unknown_scope(self):
        with self.assertRaises(ValueError):
            GigaChatProvider("model", "key", scope="wrong")

    @patch("remgu.knowledge.gigachat_provider.urlopen")
    def test_expiry_timestamp_in_seconds_is_supported(self, mocked_urlopen):
        mocked_urlopen.return_value = FakeResponse({
            "access_token": "access-token", "expires_at": 4102444800
        })
        provider = GigaChatProvider("GigaChat", "basic-authorization-key")
        self.assertEqual(provider._token(), "access-token")
        self.assertGreater(provider._expires_at.timestamp(), 4_000_000_000)

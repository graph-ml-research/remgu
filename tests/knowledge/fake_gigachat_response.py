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

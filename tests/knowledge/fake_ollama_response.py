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

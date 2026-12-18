"""Tests for the Ollama chat API adapter."""

import json

import io

import unittest

from urllib.error import HTTPError

from unittest.mock import patch

from remgu.knowledge.ollama_provider import OllamaProvider

from .fake_ollama_response import FakeResponse
from .test_ollama_provider_cases import TestOllamaProvider

__all__ = ['FakeResponse', 'TestOllamaProvider']

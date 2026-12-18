"""Tests for generic OpenAI-compatible provider JSON-mode behavior."""

import io

import json

import unittest

from urllib.error import HTTPError

from unittest.mock import patch

from remgu.knowledge.openai_compatible_provider import OpenAICompatibleProvider

from .fake_openai_response import FakeResponse
from .test_openai_compatible_provider_cases import TestOpenAICompatibleProvider

__all__ = ['FakeResponse', 'TestOpenAICompatibleProvider']

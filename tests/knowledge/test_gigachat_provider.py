"""Tests for GigaChat OAuth and chat-completions adapter."""

import json

import unittest

from unittest.mock import patch

from remgu.knowledge.gigachat_provider import GigaChatProvider

from .fake_gigachat_response import FakeResponse
from .test_gigachat_provider_cases import TestGigaChatProvider

__all__ = ['FakeResponse', 'TestGigaChatProvider']

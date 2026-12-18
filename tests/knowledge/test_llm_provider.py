"""Tests for the provider interface default structured-output behavior."""

import unittest

from remgu.knowledge.llm_provider import LLMProvider

from .fake_llm_provider import FakeProvider
from .test_llm_provider_cases import TestLLMProvider

__all__ = ['FakeProvider', 'TestLLMProvider']

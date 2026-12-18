"""Tests for the ExampleProvider interface contract."""

from __future__ import annotations

import unittest

from typing import Any

from remgu.example.example_provider import ExampleProvider

from .fake_example_provider import FakeProvider
from .test_example_provider_cases import TestExampleProvider

__all__ = ['FakeProvider', 'TestExampleProvider']

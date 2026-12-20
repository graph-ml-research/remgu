"""Tests for the ExampleProvider interface contract."""

from __future__ import annotations

import unittest

from typing import Any

from remgu.example.example_provider import ExampleProvider

from .fake_example_provider import FakeProvider


class TestExampleProvider(unittest.TestCase):
    """Verify the provider's get/describe contract."""

    def test_example_provider_supports_get_and_describe(self) -> None:
        """Resolve an example and provide its human-readable description."""
        provider: ExampleProvider = FakeProvider()
        self.assertEqual(provider.get("node-42"), {"degree": 17, "label": "fraud"})
        self.assertEqual(provider.describe("node-42"), "node-42: degree=17, label=fraud")

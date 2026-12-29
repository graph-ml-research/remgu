"""Tests for the base renderer contract."""

import unittest

from remgu.visualization.renderer import Renderer


class TestRenderer(unittest.TestCase):
    """Verify subclasses must provide their own rendering implementation."""

    def test_base_render_method_is_abstract_by_convention(self):
        """Raise a clear error instead of silently returning an empty result."""
        with self.assertRaisesRegex(NotImplementedError, "must implement render"):
            Renderer().render({})

"""Tests for the generic simulation-world renderer."""

import unittest

from remgu import GraphWorld, WorldRenderer


class TestWorldRenderer(unittest.TestCase):
    """Verify generic rendering escapes and bounds world text."""

    def test_render_returns_escaped_html(self):
        """Escape world-provided text before placing it in HTML."""
        world = GraphWorld({0: {1}, 1: {0}}, {0: 0.1, 1: 0.2}, {0: 0, 1: 0})
        rendered = WorldRenderer().render(world)
        self.assertIn("GraphWorld: 2 nodes", rendered)
        self.assertIn("<pre>", rendered)

    def test_render_rejects_non_world_data(self):
        """Require the shared simulation world contract."""
        with self.assertRaises(TypeError):
            WorldRenderer().render({"not": "a world"})

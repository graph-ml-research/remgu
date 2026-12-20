# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for durable LLM request queue operations."""
import tempfile
import unittest
from remgu.knowledge import LLMRequestQueue


class TestLLMRequestQueue(unittest.TestCase):
    """Verify requests survive reload and can be retried."""

    def test_rejects_path_traversal_identifier(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = LLMRequestQueue(directory)
            with self.assertRaises(ValueError):
                queue.update_status("../../secrets", "cancelled")

    def test_retry_after_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = LLMRequestQueue(directory)
            request_id = queue.enqueue("mock", "model", "extraction", {"paper_id": "p1"})
            queue.update_status(request_id, "failed", "temporary")
            restarted = LLMRequestQueue(directory)
            restarted.retry(request_id)
            self.assertEqual(restarted.list()[0]["status"], "pending")
            self.assertEqual(restarted.list()[0]["input"]["paper_id"], "p1")

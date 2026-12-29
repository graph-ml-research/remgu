"""Tests for the file-backed research run store."""

import tempfile
import unittest

from remgu import FileStorage


class TestFileStorage(unittest.TestCase):
    """Verify sequential IDs and active-run pointer persistence."""

    def test_run_ids_and_active_pointer_survive_storage_recreation(self):
        """Create a run directory and reload its active identifier."""
        with tempfile.TemporaryDirectory() as directory:
            storage = FileStorage(directory)
            self.assertEqual(storage.next_run_id(), "run-001")
            storage.run_path("run-001").mkdir(parents=True)
            self.assertEqual(storage.next_run_id(), "run-002")
            storage.set_active("run-001")
            self.assertEqual(FileStorage(directory).get_active(), "run-001")
            storage.clear_active("run-001")
            self.assertIsNone(storage.get_active())

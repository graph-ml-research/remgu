"""Tests for the standalone file-tree transaction class."""
import tempfile
import unittest
from pathlib import Path

from remgu.knowledge.file_tree_transaction import FileTreeTransaction


class TestFileTreeTransaction(unittest.TestCase):
    """Verify file-tree snapshots restore overwritten and newly created files."""

    def test_transaction_restores_overwritten_and_new_files(self):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "knowledge"
            nested = root / "concept"
            nested.mkdir(parents=True)
            (nested / "old.yaml").write_text("old", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "stop"):
                with FileTreeTransaction(root):
                    (nested / "old.yaml").write_text("changed", encoding="utf-8")
                    (nested / "new.yaml").write_text("new", encoding="utf-8")
                    raise RuntimeError("stop")
            self.assertEqual((nested / "old.yaml").read_text(encoding="utf-8"), "old")
            self.assertFalse((nested / "new.yaml").exists())

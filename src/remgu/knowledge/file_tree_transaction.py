# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Rollback-capable transaction for a file-backed knowledge tree."""
from __future__ import annotations

import shutil
import threading
from pathlib import Path


class FileTreeTransaction:
    """Restore a complete directory tree if a multi-file operation fails."""

    _lock = threading.RLock()

    def __init__(self, root: str | Path) -> None:
        """Prepare a transaction for one directory tree.

        Args:
            root: Directory whose files and directory structure are protected.

        Returns:
            None: Stores the transaction root and an empty snapshot.
        """
        self.root = Path(root)
        self._files: dict[Path, bytes] = {}
        self._directories: set[Path] = set()
        self._symlinks: dict[Path, str] = {}
        self._file_modes: dict[Path, int] = {}
        self._directory_modes: dict[Path, int] = {}
        self._existed = False

    def __enter__(self) -> FileTreeTransaction:
        """Acquire the process lock and capture the original tree.

        Returns:
            FileTreeTransaction: The active transaction context.
        """
        self._lock.acquire()
        try:
            self._existed = self.root.exists()
            if self.root.is_symlink():
                raise ValueError(f"Refusing transaction on symlinked directory: {self.root}")
            if self._existed:
                for path in self.root.rglob("*"):
                    relative = path.relative_to(self.root)
                    if path.is_symlink():
                        self._symlinks[relative] = str(path.readlink())
                    elif path.is_dir():
                        self._directories.add(relative)
                        self._directory_modes[relative] = path.stat().st_mode
                    elif path.is_file():
                        self._files[relative] = path.read_bytes()
                        self._file_modes[relative] = path.stat().st_mode
            return self
        except BaseException:
            self._lock.release()
            raise

    def __exit__(self, exception_type, exception, traceback) -> bool:
        """Restore the snapshot after failure and release the process lock.

        Args:
            exception_type: Exception class raised by the protected operation.
            exception: Exception raised by the protected operation, if any.
            traceback: Traceback associated with the protected exception.

        Returns:
            bool: False so the original exception continues to the caller.
        """
        try:
            if exception_type is not None:
                self._restore()
        finally:
            self._lock.release()
        return False

    def _restore(self) -> None:
        """Replace the current tree with the exact captured files and directories.

        Returns:
            None: Restores the original tree or raises if restoration fails.
        """
        if self.root.is_symlink():
            raise RuntimeError(f"Cannot roll back symlinked transaction root: {self.root}")
        if self.root.exists():
            shutil.rmtree(self.root)
        if not self._existed:
            return
        self.root.mkdir(parents=True, exist_ok=True)
        for relative in sorted(self._directories, key=lambda item: (len(item.parts), str(item))):
            target = self.root / relative
            target.mkdir(parents=True, exist_ok=True)
            target.chmod(self._directory_modes[relative])
        for relative, content in self._files.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            target.chmod(self._file_modes[relative])
        for relative, link_target in self._symlinks.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(link_target)

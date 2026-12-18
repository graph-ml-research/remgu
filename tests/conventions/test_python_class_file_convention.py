"""Repository convention: every Python file declares at most one class."""
from __future__ import annotations

import ast
from pathlib import Path
import unittest


class TestPythonClassFileConvention(unittest.TestCase):
    """Prevent multiple class declarations from returning to a Python file."""

    def test_every_python_file_contains_at_most_one_class(self) -> None:
        """Count nested and top-level class declarations across source and tests."""
        root = Path(__file__).resolve().parents[2]
        violations: list[str] = []
        filename_violations: list[str] = []
        for path in sorted(root.rglob("*.py")):
            if any(part in {".git", "__pycache__", ".venv", "venv", "build", "dist"}
                   for part in path.parts):
                continue
            if path.name.startswith("_") and path.name != "__init__.py":
                filename_violations.append(str(path.relative_to(root)))
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]
            if len(classes) > 1:
                violations.append(f"{path.relative_to(root)}: {[node.name for node in classes]}")
        self.assertEqual(violations, [], "Each .py file must declare no more than one class")
        self.assertEqual(
            filename_violations,
            [],
            "Python filenames must not start with '_' except for __init__.py",
        )

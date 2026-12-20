"""Framework-neutral model architecture introspection and automatic adapter registry."""

from __future__ import annotations

import sys

from typing import Any


class ModelAdapter:
    """Common contract for objects that can describe their model architecture.

    A model can implement ``get_architecture_dot()`` without depending on ReMgu's
    framework-specific adapters. ``ArchitectureAdapter`` uses the same contract
    while discovering a representation for an arbitrary model object.
    """

    def get_architecture_dot(self, model: object | None = None) -> str | None:
        """Return an optional Graphviz DOT description, or ``None`` if unavailable.
        
        Args:
            model: model value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str | None: An optional Graphviz DOT description, or ``None`` if unavailable.
        """
        del model
        return None

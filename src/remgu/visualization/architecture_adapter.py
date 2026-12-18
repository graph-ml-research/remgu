"""Framework-neutral model architecture introspection and automatic adapter registry."""

from __future__ import annotations

import sys

from typing import Any

from .model_adapter_impl import ModelAdapter
from .architecture_adapter_registry import ArchitectureAdapter

__all__ = ['ModelAdapter', 'ArchitectureAdapter']

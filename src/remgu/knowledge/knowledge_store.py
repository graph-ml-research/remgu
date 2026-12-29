# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Canonical file-backed store for ReMgu research knowledge."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import re
import yaml


class KnowledgeStore:
    """Store typed knowledge entities as readable YAML and Markdown files."""

    TYPES = {"paper", "concept", "instance", "method", "algorithm", "architecture", "operator", "formula", "dataset", "metric", "result", "claim", "comment", "idea", "hypothesis", "project", "person", "experiment", "relation", "proposal"}

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Initialize the knowledge store.
        
        Args:
            base_path: Existing ReMgu research root; knowledge is isolated below ``knowledge``.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.root = self.base_path / "knowledge"

    @staticmethod
    def _now() -> str:
        """Return a UTC timestamp suitable for YAML metadata.
        
        Returns:
            str: A UTC timestamp suitable for YAML metadata.
        """
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    @staticmethod
    def safe_id(value: str) -> str:
        """Normalize an identifier while retaining readable ASCII characters.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str: The str produced by this operation: normalize an identifier while retaining readable ASCII characters.
        """
        normalized = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-.")
        if not normalized:
            raise ValueError("Entity ID must contain letters or digits")
        return normalized

    def initialize(self) -> None:
        """Create the canonical knowledge directory.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.root.mkdir(parents=True, exist_ok=True)

    def entity_path(self, entity_type: str, entity_id: str) -> Path:
        """Return the canonical YAML path for an entity.
        
        Args:
            entity_type: entity type value used by this operation.
            entity_id: entity id value used by this operation.
        
        Returns:
            Path: The canonical YAML path for an entity.
        """
        if entity_type not in self.TYPES:
            raise ValueError(f"Unsupported entity type: {entity_type}")
        return self.root / entity_type / f"{self.safe_id(entity_id)}.yaml"

    def save(self, entity: dict[str, Any], overwrite: bool = False) -> Path:
        """Persist an entity while coordinating with active file-tree transactions.

        Args:
            entity: Entity mapping to persist.
            overwrite: Whether an existing entity may be replaced.

        Returns:
            Path: Canonical path of the saved entity.
        """
        from remgu.knowledge.file_tree_transaction import FileTreeTransaction
        with FileTreeTransaction._lock:
            return self._save_unlocked(entity, overwrite)

    def _save_unlocked(self, entity: dict[str, Any], overwrite: bool = False) -> Path:
        """Persist an entity without silently replacing an existing record.
        
        Args:
            entity: entity value used by this operation.
            overwrite: overwrite value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            Path: The Path produced by this operation: persist an entity without silently replacing an existing record.
        """
        data = dict(entity)
        entity_type = str(data.get("type", ""))
        entity_id = str(data.get("id", ""))
        if not entity_id or not entity_type:
            raise ValueError("Entity requires non-empty id and type")
        if entity_type not in self.TYPES:
            raise ValueError(f"Unsupported entity type: {entity_type}")
        now = self._now()
        data.setdefault("schema_version", 2)
        data.setdefault("aliases", [])
        default_visibility = (
            "shared" if data.get("schema_version", 2) in (0, 1) else
            "private" if entity_type in {"idea", "comment", "hypothesis", "person", "proposal", "experiment"}
            else "shared"
        )
        data.setdefault("visibility", default_visibility)
        if entity_type == "paper":
            data.setdefault("notes_visibility", "private")
        data.setdefault("created_at", now)
        if overwrite or not data.get("updated_at"):
            data["updated_at"] = now
        path = self.entity_path(entity_type, entity_id)
        if path.exists() and not overwrite:
            raise FileExistsError(f"Entity already exists: {entity_type}/{entity_id}")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".yaml.tmp")
        temporary.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(path)
        if entity_type == "paper":
            markdown = path.with_name("paper.md")
            if not markdown.exists():
                markdown.write_text(f"# {data.get('title', entity_id)}\n\n## Researcher notes\n\n", encoding="utf-8")
        return path

    def get(self, entity_type: str, entity_id: str) -> dict[str, Any] | None:
        """Load one entity by type and stable ID.
        
        Args:
            entity_type: entity type value used by this operation.
            entity_id: entity id value used by this operation.
        
        Returns:
            dict[str, Any] | None: The dict[str, Any] | None produced by this operation: load one entity by type and stable ID.
        """
        path = self.entity_path(entity_type, entity_id)
        if not path.is_file():
            return None
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ValueError(f"Could not read knowledge YAML {path}: {exc}") from exc
        return data if isinstance(data, dict) else None

    def list(self, entity_type: str | None = None) -> list[dict[str, Any]]:
        """Return entities in deterministic type/ID order.
        
        Args:
            entity_type: entity type value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[dict[str, Any]]: Entities in deterministic type/ID order.
        """
        if entity_type is not None and entity_type not in self.TYPES:
            raise ValueError(f"Unsupported entity type: {entity_type}")
        paths = sorted((self.root / entity_type).glob("*.yaml")) if entity_type else sorted(self.root.glob("*/*.yaml"))
        result = []
        for path in paths:
            if path.name.endswith(".tmp"):
                continue
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as exc:
                raise ValueError(f"Could not read knowledge YAML {path}: {exc}") from exc
            if isinstance(data, dict):
                result.append(data)
        return result

    def delete(self, entity_type: str, entity_id: str) -> bool:
        """Delete one entity while coordinating with active file-tree transactions.

        Args:
            entity_type: Type of the entity to delete.
            entity_id: Stable entity identifier.

        Returns:
            bool: True if the entity file existed and was removed.
        """
        from remgu.knowledge.file_tree_transaction import FileTreeTransaction
        with FileTreeTransaction._lock:
            return self._delete_unlocked(entity_type, entity_id)

    def _delete_unlocked(self, entity_type: str, entity_id: str) -> bool:
        """Delete an entity explicitly; exchange imports never invoke this method.
        
        Args:
            entity_type: entity type value used by this operation.
            entity_id: entity id value used by this operation.
        
        Returns:
            bool: The bool produced by this operation: delete an entity explicitly; exchange imports never invoke this method.
        """
        path = self.entity_path(entity_type, entity_id)
        if not path.exists():
            return False
        path.unlink()
        return True

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Explicit, previewable schema migrations for knowledge records."""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any
from remgu.knowledge.schema_registry import SchemaRegistry


class SchemaMigrator:
    """Plan and apply deterministic migrations while preserving unknown fields."""

    def __init__(self, registry: SchemaRegistry | None = None) -> None:
        """Create a migrator using the supplied schema registry.
        
        Args:
            registry: registry value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.registry = registry or SchemaRegistry()
        self.migrations = {(0, 1): self._migrate_zero_to_one, (1, 2): self._migrate_one_to_two}

    def plan(self, entity: dict[str, Any]) -> dict[str, Any]:
        """Return a migration preview without changing the caller's record.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            dict[str, Any]: A migration preview without changing the caller's record.
        """
        source = int(entity.get("schema_version", 0))
        target = self.registry.VERSION
        if source > target:
            raise ValueError(f"Entity schema version {source} is newer than supported version {target}")
        migrated = deepcopy(entity)
        steps = []
        while source < target:
            migration = self.migrations.get((source, source + 1))
            if migration is None:
                raise ValueError(f"No migration registered from schema version {source}")
            migrated = migration(migrated)
            steps.append(f"{source}->{source + 1}")
            source += 1
        errors = self.registry.validate_entity(migrated)
        if errors:
            raise ValueError("Migrated entity is not valid: " + "; ".join(errors))
        return {"from": int(entity.get("schema_version", 0)), "to": target,
                "steps": steps, "entity": migrated}

    def migrate(self, entity: dict[str, Any]) -> dict[str, Any]:
        """Apply the registered migration chain to a copy of the entity.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: apply the registered migration chain to a copy of the entity.
        """
        return self.plan(entity)["entity"]

    def migrate_store(self, store: Any, dry_run: bool = True) -> dict[str, Any]:
        """Plan every entity first; apply none if any entity cannot be migrated.
        
        Args:
            store: Persistence store used by the component.
            dry_run: dry run value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: plan every entity first; apply none if any entity cannot be migrated.
        """
        report: dict[str, Any] = {"migrated": [], "current": [], "errors": []}
        planned: list[dict[str, Any]] = []
        for entity in store.list():
            entity_type = str(entity.get("type", ""))
            entity_id = str(entity.get("id", ""))
            try:
                migration = self.plan(entity)
                if not migration["steps"]:
                    report["current"].append(f"{entity_type}:{entity_id}")
                    continue
                planned.append(migration["entity"])
                report["migrated"].append({
                    "entity": f"{entity_type}:{entity_id}", "steps": migration["steps"],
                })
            except Exception as exc:
                report["errors"].append(f"{entity_type}:{entity_id}: {exc}")
        if not dry_run and not report["errors"]:
            for entity in planned:
                store.save(entity, overwrite=True)
            report["applied"] = [f"{item['type']}:{item['id']}" for item in planned]
        else:
            report["applied"] = []
        report["dry_run"] = dry_run
        return report

    @staticmethod
    def _migrate_zero_to_one(entity: dict[str, Any]) -> dict[str, Any]:
        """Add v1 common metadata defaults without deleting legacy fields.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: add v1 common metadata defaults without deleting legacy fields.
        """
        migrated = deepcopy(entity)
        timestamp = datetime.now(timezone.utc).isoformat()
        migrated.setdefault("schema_version", 1)
        migrated.setdefault("created_at", timestamp)
        migrated.setdefault("updated_at", migrated.get("created_at", timestamp))
        if migrated.get("type") == "paper":
            migrated.setdefault("authors", [])
            migrated.setdefault("year", None)
            migrated.setdefault("extra", {})
        return migrated

    @staticmethod
    def _migrate_one_to_two(entity: dict[str, Any]) -> dict[str, Any]:
        """Add explicit visibility, aliases and private-by-default paper-note metadata.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: add explicit visibility, aliases and private-by-default paper-note metadata.
        """
        migrated = deepcopy(entity)
        timestamp = datetime.now(timezone.utc).isoformat()
        migrated.setdefault("created_at", timestamp)
        migrated.setdefault("updated_at", migrated.get("created_at", timestamp))
        migrated.setdefault("visibility", "shared")
        migrated.setdefault("aliases", [])
        if migrated.get("type") == "paper":
            migrated.setdefault("authors", [])
            migrated.setdefault("year", None)
            migrated.setdefault("extra", {})
            migrated.setdefault("notes_visibility", "private")
        migrated["schema_version"] = 2
        return migrated

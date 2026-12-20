# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Read-only structural and semantic validation of ReMgu workspaces."""
from __future__ import annotations

from pathlib import Path
from typing import Any
import yaml

from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_validator import KnowledgeValidator


class WorkspaceCompatibilityChecker:
    """Inspect workspace structure, YAML, entity schemas and typed references without mutation."""

    REQUIRED_DIRECTORIES = ("runs", "knowledge", "papers", "discovery/materials", "discovery/sessions")

    def inspect(self, base_path: str | Path) -> dict[str, Any]:
        """Inspect.
        
        Args:
            base_path: base path value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: inspect.
        """
        root = Path(base_path)
        checks: list[dict[str, Any]] = []
        semantic_errors: list[str] = []
        semantic_warnings: list[str] = []
        for relative in self.REQUIRED_DIRECTORIES:
            path = root / relative
            checks.append({"path": relative, "exists": path.exists(), "kind": "directory"})
        for path in sorted(root.rglob("*.yaml")) if root.exists() else []:
            try:
                content = yaml.safe_load(path.read_text(encoding="utf-8"))
                parseable = content is not None
                checks.append({"path": str(path.relative_to(root)), "exists": True,
                               "kind": "yaml", "parseable": parseable})
                if not parseable:
                    semantic_errors.append(f"{path.relative_to(root)}: YAML document is empty")
            except (OSError, yaml.YAMLError) as exc:
                checks.append({"path": str(path.relative_to(root)), "exists": True,
                               "kind": "yaml", "parseable": False, "error": str(exc)})
                semantic_errors.append(f"{path.relative_to(root)}: {exc}")

        knowledge_root = root / "knowledge"
        if knowledge_root.is_dir():
            try:
                validator = KnowledgeValidator(KnowledgeStore(root))
                semantic_errors.extend(validator.validate())
                semantic_warnings.extend(validator.warnings)
            except (OSError, ValueError, yaml.YAMLError) as exc:
                semantic_errors.append(f"knowledge semantic validation failed: {exc}")

        materials_root = root / "discovery" / "materials"
        if materials_root.is_dir():
            known_materials: dict[str, dict[str, Any]] = {}
            for path in materials_root.glob("*.yaml"):
                try:
                    material = yaml.safe_load(path.read_text(encoding="utf-8"))
                    if isinstance(material, dict) and material.get("id"):
                        known_materials[str(material["id"])] = material
                except (OSError, yaml.YAMLError):
                    continue
            for material_id, material in known_materials.items():
                for link in material.get("links", []) or []:
                    target = str(link.get("target_id", "")) if isinstance(link, dict) else ""
                    target_type = str(link.get("target_type", "")) if isinstance(link, dict) else ""
                    if target and target_type in {str(item.get("type")) for item in known_materials.values()}:
                        target_material = known_materials.get(target)
                        if target_material is None or target_material.get("type") != target_type:
                            semantic_errors.append(f"discovery material {material_id}: unresolved or mistyped link target {target}")

        return {"root": str(root), "checks": checks, "semantic_errors": semantic_errors,
                "semantic_warnings": semantic_warnings,
                "valid": not semantic_errors and all(item.get("parseable", True) for item in checks),
                "validation_scope": ["directory_layout", "yaml_syntax", "knowledge_schemas",
                                     "knowledge_references", "discovery_material_links"]}

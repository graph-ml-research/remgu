# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Hypothesis lifecycle and links to existing ReMgu experiment runs."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore


class HypothesisManager:
    """Manage hypothesis states and references without duplicating experiment metrics."""

    STATUSES = {"proposed", "under_review", "accepted", "planned", "active", "testing", "supported", "rejected", "inconclusive", "archived"}

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind hypothesis operations to the existing research workspace.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def create_from_idea(self, idea_id: str, text: str, project_id: str | None = None,
                         visibility: str = "private", people: list[str] | None = None,
                         related_papers: list[str] | None = None,
                         related_concepts: list[str] | None = None,
                         related_methods: list[str] | None = None) -> str:
        """Create a proposed hypothesis derived from an existing idea.
        
        Args:
            idea_id: idea id value used by this operation.
            text: Text content to process.
            project_id: project id value used by this operation. Optional; defaults to the configured value.
            visibility: visibility value used by this operation. Optional; defaults to the configured value.
            people: people value used by this operation. Optional; defaults to the configured value.
            related_papers: related papers value used by this operation. Optional; defaults to the configured value.
            related_concepts: related concepts value used by this operation. Optional; defaults to the configured value.
            related_methods: related methods value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: create a proposed hypothesis derived from an existing idea.
        """
        if self.store.get("idea", idea_id) is None:
            raise KeyError(f"Source idea not found: {idea_id}")
        number = max([int(str(item.get("id", "hypothesis-000")).split("-")[-1])
                      for item in self.store.list("hypothesis")
                      if str(item.get("id", "")).split("-")[-1].isdigit()] or [0]) + 1
        entity_id = f"hypothesis-{number:03d}"
        entity = {"id": entity_id, "type": "hypothesis", "text": text,
                  "derived_from": [idea_id], "project_id": project_id, "visibility": visibility,
                  "applies_to": {"people": list(people or []),
                                 "projects": [project_id] if project_id else []},
                  "status": "proposed", "experiments": [], "criteria": None,
                  "provenance": {"created_by": "researcher", "review_status": "accepted"}}
        for field, values in (("related_papers", related_papers),
                              ("related_concepts", related_concepts),
                              ("related_methods", related_methods)):
            if values:
                entity[field] = list(values)
        self.store.save(entity)
        return entity_id

    def set_status(self, hypothesis_id: str, status: str, interpretation: str | None = None) -> None:
        """Change lifecycle state explicitly; terminal scientific states require interpretation.
        
        Args:
            hypothesis_id: hypothesis id value used by this operation.
            status: status value used by this operation.
            interpretation: interpretation value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if status not in self.STATUSES:
            raise ValueError(f"Unsupported hypothesis status: {status}")
        entity = self._get(hypothesis_id)
        if status in {"supported", "rejected", "inconclusive"} and not interpretation:
            raise ValueError("A scientific interpretation is required for a terminal hypothesis status")
        entity["status"] = status
        if interpretation:
            entity.setdefault("interpretations", []).append({
                "text": interpretation, "created_at": datetime.now(timezone.utc).isoformat()
            })
        entity["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.save(entity, overwrite=True)

    def link_run(self, hypothesis_id: str, run_id: str, annotation: str | None = None) -> None:
        """Link an existing ReMgu run by ID without copying its metrics or artifacts.
        
        Args:
            hypothesis_id: hypothesis id value used by this operation.
            run_id: run id value used by this operation.
            annotation: annotation value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        entity = self._get(hypothesis_id)
        if Path(run_id).name != run_id or run_id in {"", ".", ".."}:
            raise ValueError(f"Invalid ReMgu run ID: {run_id}")
        run_path = self.store.base_path / "runs" / run_id / "run.yaml"
        if not run_path.is_file():
            raise FileNotFoundError(f"ReMgu run not found: {run_id}")
        references = list(entity.get("experiments", []))
        if run_id not in references:
            references.append(run_id)
        entity["experiments"] = references
        if annotation:
            entity.setdefault("experiment_annotations", {})[run_id] = annotation
        entity["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.save(entity, overwrite=True)

    def link_result(self, hypothesis_id: str, result_id: str) -> None:
        """Link an existing canonical Result entity without copying its measurements.
        
        Args:
            hypothesis_id: hypothesis id value used by this operation.
            result_id: result id value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if self.store.get("result", result_id) is None:
            raise KeyError(f"Result not found: {result_id}")
        entity = self._get(hypothesis_id)
        references = list(entity.get("results", []))
        if result_id not in references:
            references.append(result_id)
        entity["results"] = references
        entity["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.save(entity, overwrite=True)

    def _get(self, hypothesis_id: str) -> dict[str, Any]:
        """Load a hypothesis or raise a clear key error.
        
        Args:
            hypothesis_id: hypothesis id value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: load a hypothesis or raise a clear key error.
        """
        entity = self.store.get("hypothesis", hypothesis_id)
        if entity is None:
            raise KeyError(f"Hypothesis not found: {hypothesis_id}")
        return entity

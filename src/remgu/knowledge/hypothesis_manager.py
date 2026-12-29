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

    STATUSES = {"idea", "under_investigation", "needs_evidence", "proposed", "under_review", "accepted", "planned", "active", "testing", "supported", "rejected", "inconclusive", "archived"}

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind hypothesis operations to the existing research workspace.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def create(self, text: str, *, hypothesis_type: str = "hypothesis",
               author: str = "researcher", status: str = "idea",
               linked_materials: list[str] | None = None,
               linked_concepts: list[str] | None = None,
               linked_relations: list[str] | None = None,
               linked_claims: list[str] | None = None,
               linked_results: list[str] | None = None,
               provenance: dict[str, Any] | None = None) -> str:
        """Create a research note using the existing knowledge store.

        Args:
            text: Research question, hypothesis, observation or note text.
            hypothesis_type: Supported record kind such as hypothesis, question or observation.
            author: Researcher identifier or display name.
            status: Initial lifecycle status.
            linked_materials: Existing paper/material IDs to associate with the note.
            linked_concepts: Existing concept IDs to associate with the note.
            linked_relations: Existing relation IDs to associate with the note.
            linked_claims: Existing claim IDs to associate with the note.
            linked_results: Existing result IDs to associate with the note.
            provenance: Optional origin metadata retained with the record.

        Returns:
            str: ID of the created knowledge record.
        """
        allowed_types = {"hypothesis", "question", "observation", "comment",
                         "criticism", "experiment_idea"}
        if hypothesis_type not in allowed_types:
            raise ValueError(f"Unsupported research note type: {hypothesis_type}")
        if not text.strip():
            raise ValueError("Research note text must not be empty")
        if status not in self.STATUSES and status not in {"idea", "needs_evidence"}:
            raise ValueError(f"Unsupported research note status: {status}")
        number = max([int(str(item.get("id", "hypothesis-000")).split("-")[-1])
                      for item in self.store.list("hypothesis")
                      if str(item.get("id", "")).split("-")[-1].isdigit()] or [0]) + 1
        entity_id = f"hypothesis-{number:03d}"
        entity = {"id": entity_id, "type": "hypothesis", "note_type": hypothesis_type,
                  "text": text.strip(), "status": status, "author": author,
                  "linked_materials": list(linked_materials or []),
                  "linked_concepts": list(linked_concepts or []),
                  "linked_relations": list(linked_relations or []),
                  "linked_claims": list(linked_claims or []),
                  "linked_results": list(linked_results or []),
                  "provenance": dict(provenance or {"source": "researcher",
                                                     "review_status": "unreviewed"}),
                  "history": []}
        entity["created_at"] = datetime.now(timezone.utc).isoformat()
        self.store.save(entity)
        return entity_id

    def update_text(self, hypothesis_id: str, text: str, author: str | None = None) -> None:
        """Update note text and append an auditable history entry.

        Args:
            hypothesis_id: Existing research note identifier.
            text: Replacement text; must not be blank.
            author: Optional editor identifier stored in the history entry.

        Returns:
            None: Saves the updated note and its previous text in history.
        """
        if not text.strip():
            raise ValueError("Research note text must not be empty")
        entity = self._get(hypothesis_id)
        timestamp = datetime.now(timezone.utc).isoformat()
        entity.setdefault("history", []).append({"field": "text", "old": entity.get("text"),
                                                "new": text.strip(), "author": author,
                                                "changed_at": timestamp})
        entity["text"] = text.strip()
        entity["updated_at"] = timestamp
        self.store.save(entity, overwrite=True)

    def link_entity(self, hypothesis_id: str, entity_type: str, entity_id: str) -> None:
        """Attach an existing material or knowledge entity without copying it.

        Args:
            hypothesis_id: Research note receiving the link.
            entity_type: Target kind: paper, concept, relation, claim or result.
            entity_id: Existing target entity identifier.

        Returns:
            None: Persists a unique link and an audit history entry.
        """
        fields = {"paper": "linked_materials", "concept": "linked_concepts",
                  "relation": "linked_relations", "claim": "linked_claims",
                  "result": "linked_results"}
        if entity_type not in fields:
            raise ValueError(f"Unsupported linked entity type: {entity_type}")
        target = self.store.get(entity_type, entity_id)
        if target is None and entity_type == "paper":
            from remgu.knowledge.research_material_manager import ResearchMaterialManager
            target = ResearchMaterialManager(self.store.base_path).get(entity_id)
        if target is None:
            raise KeyError(f"{entity_type} not found: {entity_id}")
        entity = self._get(hypothesis_id)
        field = fields[entity_type]
        links = list(entity.get(field, []))
        if entity_id not in links:
            links.append(entity_id)
            entity[field] = links
            entity.setdefault("history", []).append({"field": field, "added": entity_id,
                                                    "changed_at": datetime.now(timezone.utc).isoformat()})
            entity["updated_at"] = datetime.now(timezone.utc).isoformat()
            self.store.save(entity, overwrite=True)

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
        timestamp = datetime.now(timezone.utc).isoformat()
        previous_status = entity.get("status")
        entity.setdefault("history", []).append({"field": "status", "old": previous_status,
                                                "new": status, "changed_at": timestamp})
        entity["status"] = status
        if interpretation:
            entity.setdefault("interpretations", []).append({
                "text": interpretation, "created_at": timestamp
            })
        entity["updated_at"] = timestamp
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
        timestamp = datetime.now(timezone.utc).isoformat()
        entity.setdefault("history", []).append({"field": "experiments", "added": run_id,
                                                "changed_at": timestamp})
        entity["updated_at"] = timestamp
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
        timestamp = datetime.now(timezone.utc).isoformat()
        entity.setdefault("history", []).append({"field": "results", "added": result_id,
                                                "changed_at": timestamp})
        entity["updated_at"] = timestamp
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

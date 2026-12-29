# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Human-reviewed proposals with partial acceptance and a durable audit trail."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any
from pathlib import Path
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.knowledge_validator import KnowledgeValidator
from remgu.knowledge.schema_registry import SchemaRegistry


class ProposalManager:
    """Create, inspect, edit and selectively accept proposed knowledge changes."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind proposal operations to the canonical store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store

    def create(self, proposal: dict[str, Any]) -> str:
        """Persist a proposal with proposed status and review metadata.
        
        Args:
            proposal: proposal value used by this operation.
        
        Returns:
            str: The str produced by this operation: persist a proposal with proposed status and review metadata.
        """
        data = dict(proposal)
        existing_numbers = [int(str(item.get("id", "")).split("-")[-1])
                            for item in self.store.list("proposal")
                            if str(item.get("id", "")).split("-")[-1].isdigit()]
        data.setdefault("id", f"proposal-{max(existing_numbers, default=0) + 1:03d}")
        data["type"] = "proposal"
        data.setdefault("status", "proposed")
        data.setdefault("created_at", datetime.now(timezone.utc).isoformat())
        data.setdefault("provenance", {"created_by": "llm", "review_status": "unreviewed"})
        self.store.save(data)
        return str(data["id"])

    def edit(self, proposal_id: str, payload: dict[str, Any]) -> None:
        """Replace a proposal payload after explicit researcher editing.
        
        Args:
            proposal_id: proposal id value used by this operation.
            payload: payload value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        proposal = self._get(proposal_id)
        proposal["payload"] = dict(payload)
        proposal["status"] = "modified"
        proposal["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.store.save(proposal, overwrite=True)

    def review(self, proposal_id: str, decision: str, edited: dict[str, Any] | None = None,
               replace_existing: bool = False, selected_items: list[str] | None = None,
               reviewer: str | None = None) -> list[str]:
        """Review selected proposal items as one rollback-capable file transaction.

        Args:
            proposal_id: Proposal identifier to review.
            decision: Either accept or reject.
            edited: Optional edited payload to review instead of the stored payload.
            replace_existing: Whether explicitly approved canonical records may be replaced.
            selected_items: Optional item IDs limiting the review batch.
            reviewer: Optional researcher identifier recorded in the audit history.

        Returns:
            list[str]: Labels of proposal items accepted by this operation.
        """
        from remgu.knowledge.file_tree_transaction import FileTreeTransaction
        with FileTreeTransaction(self.store.root):
            return self._review_items(proposal_id, decision, edited, replace_existing,
                                      selected_items, reviewer)

    def _review_items(self, proposal_id: str, decision: str, edited: dict[str, Any] | None = None,
               replace_existing: bool = False, selected_items: list[str] | None = None,
               reviewer: str | None = None) -> list[str]:
        """Accept or reject all or selected proposal items with a durable audit record.
        
        Args:
            proposal_id: proposal id value used by this operation.
            decision: decision value used by this operation.
            edited: edited value used by this operation. Optional; defaults to the configured value.
            replace_existing: replace existing value used by this operation. Optional; defaults to the configured value.
            selected_items: selected items value used by this operation. Optional; defaults to the configured value.
            reviewer: reviewer value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[str]: The list[str] produced by this operation: accept or reject all or selected proposal items with a durable audit record.
        """
        proposal = self._get(proposal_id)
        if decision not in {"accept", "reject"}:
            raise ValueError("Decision must be accept or reject")
        now = datetime.now(timezone.utc).isoformat()
        payload = edited if edited is not None else proposal.get("payload")
        if not isinstance(payload, dict):
            raise ValueError("Proposal has no entity payload to review")
        items = self._payload_items(payload)
        already_accepted = set((proposal.get("review") or {}).get("accepted_items", []))
        already_rejected = set((proposal.get("review") or {}).get("rejected_items", []))
        reviewed_ids = {label.split(":", 1)[-1] for label in already_accepted | already_rejected}
        manually_edited = edited is not None or proposal.get("status") == "modified"
        if selected_items is None:
            candidates = [(kind, item) for kind, item in items
                          if str(item.get("id", "")) not in reviewed_ids]
        else:
            wanted = set(selected_items)
            candidates = [(kind, item) for kind, item in items
                          if str(item.get("id", "")) in wanted or f"{kind}:{item.get('id')}" in wanted]
            candidates = [(kind, item) for kind, item in candidates
                          if str(item.get("id", "")) not in reviewed_ids]
        if not candidates:
            raise ValueError("No unreviewed proposal items matched the requested selection")
        accepted: list[str] = []
        rejected: list[str] = []
        modified: list[str] = []
        if decision == "accept":
            schema_candidates = [(kind, item) for kind, item in candidates if kind == "schema_extension"]
            note_candidates = [(kind, item) for kind, item in candidates if kind == "paper_notes_revision"]
            canonical_candidates = [(kind, item) for kind, item in candidates
                                    if kind not in {"schema_extension", "paper_notes_revision"}]
            planned = [dict(item) for _, item in canonical_candidates]
            for entity in planned:
                entity.setdefault("schema_version", SchemaRegistry.VERSION)
                entity.setdefault("aliases", [])
                entity.setdefault(
                    "visibility",
                    "private" if entity.get("type") in {"idea", "comment", "hypothesis", "person", "experiment"}
                    else "shared",
                )
                entity.setdefault("created_at", now)
                entity.setdefault("updated_at", now)
            self._validate_batch(planned, replace_existing)
            for _, item in note_candidates:
                paper_id = str(item.get("paper_id", ""))
                if self.store.get("paper", paper_id) is None:
                    raise KeyError(f"Paper for note revision not found: {paper_id}")
                source_path = (self.store.base_path / str(item.get("content_file", ""))).resolve()
                try:
                    source_path.relative_to(self.store.base_path.resolve())
                except ValueError as exc:
                    raise ValueError("Paper-note revision path escapes the research workspace") from exc
                if not source_path.is_file():
                    raise FileNotFoundError(f"Paper-note revision content not found: {item.get('content_file')}")
                target_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
                if target_path.is_symlink():
                    raise ValueError(f"Refusing to overwrite symlinked paper notes: {target_path}")
                if target_path.exists() and not replace_existing:
                    raise FileExistsError(
                        f"Paper notes already exist for {paper_id}; explicit --replace is required"
                    )
            # All canonical entities and note revisions are validated before the first write.
            for entity in planned:
                label = f"{entity.get('type')}:{entity.get('id')}"
                existing = self.store.get(str(entity.get("type", "")), str(entity.get("id", "")))
                if existing is not None:
                    modified.append(label)
                provenance = dict(entity.get("provenance") or {})
                provenance["review_status"] = "accepted"
                provenance["reviewed_by"] = reviewer
                provenance["reviewed_at"] = now
                entity["provenance"] = provenance
                self.store.save(entity, overwrite=replace_existing)
                accepted.append(label)
            # Schema proposals are approved as design decisions but never mutate runtime schemas.
            accepted.extend(f"schema_extension:{item.get('id')}" for _, item in schema_candidates)
            # Imported paper-note revisions replace canonical notes only after explicit review.
            for _, item in note_candidates:
                paper_id = str(item.get("paper_id", ""))
                if self.store.get("paper", paper_id) is None:
                    raise KeyError(f"Paper for note revision not found: {paper_id}")
                relative = str(item.get("content_file", ""))
                source_path = (self.store.base_path / relative).resolve()
                try:
                    source_path.relative_to(self.store.base_path.resolve())
                except ValueError as exc:
                    raise ValueError("Paper-note revision path escapes the research workspace") from exc
                if not source_path.is_file():
                    raise FileNotFoundError(f"Paper-note revision content not found: {relative}")
                target_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
                if target_path.is_symlink():
                    raise ValueError(f"Refusing to overwrite symlinked paper notes: {target_path}")
                if target_path.exists() and not replace_existing:
                    raise FileExistsError(
                        f"Paper notes already exist for {paper_id}; explicit --replace is required"
                    )
                if target_path.exists():
                    backup_dir = self.store.base_path / "knowledge" / "history" / "note-backups"
                    backup_dir.mkdir(parents=True, exist_ok=True)
                    backup_path = backup_dir / f"{self.store.safe_id(paper_id)}-{now.replace(':', '').replace('-', '')}.md"
                    backup_path.write_bytes(target_path.read_bytes())
                    modified.append(f"paper-notes:{paper_id}")
                target_path.parent.mkdir(parents=True, exist_ok=True)
                target_path.write_bytes(source_path.read_bytes())
                accepted.append(f"paper_notes_revision:{item.get('id')}")
        else:
            rejected = [f"{kind}:{item.get('id')}" for kind, item in candidates]

        review = dict(proposal.get("review") or {})
        review["accepted_items"] = sorted(already_accepted | set(accepted))
        review["rejected_items"] = sorted(already_rejected | set(rejected))
        review["reviewer"] = reviewer
        review["reviewed_at"] = now
        review["last_decision"] = decision
        review["selected_items"] = selected_items
        proposal["review"] = review
        proposal["updated_at"] = now
        total_ids = {str(item.get("id")) for _, item in items}
        completed_ids = {label.split(":", 1)[-1] for label in review["accepted_items"] + review["rejected_items"]}
        if total_ids.issubset(completed_ids):
            if review["accepted_items"] and review["rejected_items"]:
                proposal["status"] = "partially_accepted"
            elif review["accepted_items"]:
                proposal["status"] = "accepted"
            else:
                proposal["status"] = "rejected"
        elif review["accepted_items"] or review["rejected_items"]:
            proposal["status"] = "partially_reviewed"
        else:
            proposal["status"] = "modified" if edited is not None else "proposed"
        self.store.save(proposal, overwrite=True)
        self._write_history(proposal_id, decision, accepted, rejected, modified, reviewer, now,
                            manually_edited)
        return accepted

    def _validate_batch(self, entities: list[dict[str, Any]], replace_existing: bool) -> None:
        """Validate schemas, typed references, run links and ID collisions before writes.
        
        Args:
            entities: entities value used by this operation.
            replace_existing: replace existing value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        from remgu.knowledge.schema_registry import SchemaRegistry
        registry = SchemaRegistry()
        current = self.store.list()
        known_entities = {str(item.get("id")): item for item in current}
        batch_ids: set[str] = set()
        errors = []
        collisions = []
        for entity in entities:
            entity_id = str(entity.get("id", ""))
            if entity_id in batch_ids:
                errors.append(f"Duplicate ID within proposal batch: {entity_id}")
            batch_ids.add(entity_id)
            for message in registry.validate_entity(entity):
                errors.append(f"{entity.get('type')}:{entity_id}: {message}")
            entity_type = str(entity.get("type", ""))
            existing = self.store.get(entity_type, entity_id)
            if existing is not None and not replace_existing:
                collisions.append(f"{entity_type}:{entity_id} already exists; explicit --replace is required")
            elif entity_id in known_entities and str(known_entities[entity_id].get("type")) != entity_type:
                collisions.append(f"ID {entity_id} already belongs to type {known_entities[entity_id].get('type')}")
        for entity in entities:
            known_entities[str(entity.get("id"))] = entity
        for entity in entities:
            entity_type, entity_id = str(entity.get("type", "")), str(entity.get("id", ""))
            for field, target, expected_type in KnowledgeValidator._references(entity):
                if field in {"experiments", "run_id"} and entity_type in {"idea", "hypothesis", "experiment"}:
                    if Path(target).name != target or target in {"", ".", ".."}:
                        errors.append(f"{entity_type}:{entity_id}: invalid ReMgu run ID {target}")
                        continue
                    run_path = self.store.base_path / "runs" / target / "run.yaml"
                    if not run_path.is_file():
                        errors.append(f"{entity_type}:{entity_id}: unresolved ReMgu run reference {target}")
                    continue
                target_entity = known_entities.get(target)
                if target_entity is None:
                    errors.append(f"{entity_type}:{entity_id}: unresolved {field} reference {target}")
                elif expected_type and target_entity.get("type") != expected_type:
                    errors.append(
                        f"{entity_type}:{entity_id}: {field} reference {target} has type "
                        f"{target_entity.get('type')}, expected {expected_type}"
                    )
            if entity_type == "relation":
                for field in ("source", "target"):
                    if str(entity.get(field, "")) not in known_entities:
                        errors.append(f"relation:{entity_id}: unresolved {field} {entity.get(field)}")
                errors.extend(
                    f"relation:{entity_id}: {message}"
                    for message in KnowledgeValidator._relation_compatibility_errors(entity, known_entities)
                )
        if collisions:
            raise FileExistsError("; ".join(collisions))
        if errors:
            raise ValueError("Proposal validation failed before canonical update: " + "; ".join(errors))

    def _get(self, proposal_id: str) -> dict[str, Any]:
        """Load a proposal or raise a clear key error.
        
        Args:
            proposal_id: proposal id value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: load a proposal or raise a clear key error.
        """
        proposal = self.store.get("proposal", proposal_id)
        if proposal is None:
            raise KeyError(f"Proposal not found: {proposal_id}")
        return proposal

    @staticmethod
    def _payload_items(payload: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        """Flatten supported proposal shapes into independently reviewable entities.
        
        Args:
            payload: payload value used by this operation.
        
        Returns:
            list[tuple[str, dict[str, Any]]]: The list[tuple[str, dict[str, Any]]] produced by this operation: flatten supported proposal shapes into independently reviewable entities.
        """
        result: list[tuple[str, dict[str, Any]]] = []
        if isinstance(payload.get("entities"), list):
            for item in payload["entities"]:
                if isinstance(item, dict):
                    result.append((str(item.get("type", "entity")), item))
        singular = {"concepts": "concept", "instances": "instance", "methods": "method",
                    "algorithms": "algorithm", "architectures": "architecture", "operators": "operator",
                    "formulas": "formula", "datasets": "dataset", "metrics": "metric",
                    "claims": "claim", "results": "result", "relations": "relation",
                    "comments": "comment", "ideas": "idea", "hypotheses": "hypothesis"}
        for key, entity_type in singular.items():
            values = payload.get(key, [])
            if isinstance(values, dict):
                values = values.get("proposed", []) or values.get("items", [])
            if isinstance(values, list):
                for item in values:
                    if isinstance(item, dict):
                        entity = dict(item)
                        entity.setdefault("type", entity_type)
                        result.append((key, entity))
        for index, item in enumerate(payload.get("schema_extensions", []) or [], start=1):
            if isinstance(item, dict):
                extension = dict(item)
                extension.setdefault("id", f"schema-extension-{index:03d}")
                result.append(("schema_extension", extension))
        for index, item in enumerate(payload.get("paper_notes_revisions", []) or [], start=1):
            if isinstance(item, dict):
                revision = dict(item)
                revision.setdefault("id", f"paper-notes-revision-{index:03d}")
                result.append(("paper_notes_revision", revision))
        if not result and payload.get("type") and payload.get("id"):
            result.append((str(payload["type"]), payload))
        # Deduplicate the same object if the proposal exposes both entities and typed groups.
        unique: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
        for kind, item in result:
            unique[(str(item.get("type", kind)), str(item.get("id", "")))] = (kind, item)
        return list(unique.values())

    def _write_history(self, proposal_id: str, decision: str, accepted: list[str],
                       rejected: list[str], modified: list[str], reviewer: str | None,
                       timestamp: str, manually_edited: bool) -> None:
        """Append a review event without relying on Git history.
        
        Args:
            proposal_id: proposal id value used by this operation.
            decision: decision value used by this operation.
            accepted: accepted value used by this operation.
            rejected: rejected value used by this operation.
            modified: modified value used by this operation.
            reviewer: reviewer value used by this operation.
            timestamp: timestamp value used by this operation.
            manually_edited: manually edited value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        history = self.store.base_path / "knowledge" / "history"
        history.mkdir(parents=True, exist_ok=True)
        event_id = f"{timestamp.replace(':', '').replace('-', '')}-{proposal_id}"
        path = history / f"{self.store.safe_id(event_id)}.yaml"
        import yaml
        record = {"proposal_id": proposal_id, "decision": decision,
                  "accepted_entities": accepted, "rejected_entities": rejected,
                  "modified_entities": modified, "reviewer": reviewer,
                  "timestamp": timestamp, "manually_edited": manually_edited}
        path.write_text(yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding="utf-8")

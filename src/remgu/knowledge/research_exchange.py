# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Safe, privacy-aware, idempotent Research Exchange bundles."""
from __future__ import annotations
import hashlib
import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
import yaml
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.proposal_manager import ProposalManager
from remgu.knowledge.schema_registry import SchemaRegistry
from remgu.knowledge.knowledge_validator import KnowledgeValidator


class ResearchExchange:
    """Create and import self-contained ZIP bundles without destructive merges."""

    FORMAT_VERSION = 1
    MAX_BUNDLE_BYTES = 100 * 1024 * 1024
    MAX_FILES = 10000
    REFERENCE_FIELDS = ("concept_ids", "related_papers", "related_ideas", "experiments",
                        "claims", "comments", "ideas", "hypotheses", "broader", "narrower",
                        "related_concepts", "related_methods", "derived_from", "inspired_by",
                        "related_entities", "concepts", "instances", "methods", "algorithms",
                        "architectures", "operators", "formulas", "datasets", "metrics",
                        "results", "evidence", "relations", "papers", "people", "projects",
                        "participants", "members", "related_people", "related_projects")

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind exchange operations to a knowledge store.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store
        self.registry = SchemaRegistry()

    def export(self, output: str | Path, person: str | None = None, project: str | None = None,
               recipient: str | None = None, paper: str | None = None, since: str | None = None,
               include_private: bool = False, experiment_archive: str | Path | None = None) -> Path:
        """Export filtered knowledge, its permitted transitive dependencies and optional run archive.
        
        Args:
            output: output value used by this operation.
            person: person value used by this operation. Optional; defaults to the configured value.
            project: project value used by this operation. Optional; defaults to the configured value.
            recipient: recipient value used by this operation. Optional; defaults to the configured value.
            paper: Publication record being processed. Optional; defaults to the configured value.
            since: since value used by this operation. Optional; defaults to the configured value.
            include_private: include private value used by this operation. Optional; defaults to the configured value.
            experiment_archive: experiment archive value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            Path: The Path produced by this operation: export filtered knowledge, its permitted transitive dependencies and optional run archive.
        """
        destination = Path(output)
        if destination.exists():
            raise FileExistsError(f"Exchange bundle already exists: {destination}")
        entities = self.store.list()
        by_id = {str(item.get("id")): item for item in entities}
        excluded: list[dict[str, str]] = []
        included: dict[str, dict[str, Any]] = {}

        excluded_keys: set[tuple[str, str]] = set()

        # Select roots. With no filters this retains the original full-workspace export behaviour.
        roots = []
        for entity in entities:
            entity_id = str(entity.get("id", ""))
            if entity.get("type") == "proposal":
                self._record_excluded(excluded, excluded_keys, entity_id, "unreviewed_proposals_are_not_exported")
                continue
            if paper and entity_id != paper and entity.get("type") == "paper":
                continue
            if paper and entity_id != paper and entity.get("type") != "paper":
                continue
            if since and str(entity.get("updated_at", entity.get("created_at", ""))) < since:
                continue
            applies = entity.get("applies_to", {}) or {}
            applies_people = applies.get("people", []) if isinstance(applies, dict) else []
            applies_projects = applies.get("projects", []) if isinstance(applies, dict) else []
            if person and (applies_people or applies_projects) and person not in applies_people:
                # A project-only item is not automatically shared with a person.
                if entity.get("type") in {"idea", "hypothesis", "comment"}:
                    continue
            if project and applies_projects and project not in applies_projects:
                if entity.get("type") in {"idea", "hypothesis", "comment"}:
                    continue
            if person and entity.get("type") in {"idea", "hypothesis", "comment"}:
                if person not in applies_people and person not in (entity.get("shared_with", []) or []):
                    if entity.get("visibility", "shared") == "shared":
                        continue
            if project and entity.get("type") in {"idea", "hypothesis", "comment"}:
                if entity.get("visibility", "shared") == "shared" and project not in applies_projects:
                    continue
                if applies_projects and project not in applies_projects:
                    continue
            if person or project:
                if entity.get("type") == "project" and project and entity_id != project:
                    continue
                if entity.get("type") == "person" and person and entity_id != person:
                    continue
                if entity.get("type") not in {"idea", "hypothesis", "comment", "person", "project"}:
                    # Shared/public concepts and papers are dependencies, not broad archive roots.
                    if entity.get("visibility", "shared") != "public":
                        continue
            allowed, reason = self._permitted(entity, person, project, paper, since, include_private)
            if allowed:
                roots.append(entity)
            else:
                self._record_excluded(excluded, excluded_keys, entity_id, reason)

        if paper:
            target_paper = by_id.get(paper)
            if target_paper is None:
                raise KeyError(f"Paper not found: {paper}")
            if target_paper not in roots:
                allowed, reason = self._permitted(target_paper, person, project, paper, since, include_private)
                if not allowed:
                    raise PermissionError(f"Requested paper cannot be exported: {reason}")
                roots.append(target_paper)

        pending = [str(item.get("id")) for item in roots]
        while pending:
            entity_id = pending.pop()
            if entity_id in included or entity_id not in by_id:
                continue
            entity = by_id[entity_id]
            if entity.get("type") == "proposal":
                self._record_excluded(excluded, excluded_keys, entity_id, "unreviewed_proposals_are_not_exported")
                continue
            allowed, reason = self._permitted(entity, person, project, paper, since, include_private)
            if not allowed:
                self._record_excluded(excluded, excluded_keys, entity_id, reason)
                continue
            included[entity_id] = entity
            references = self._reference_ids(entity)
            if person and person in by_id:
                references.append(person)
            if project and project in by_id:
                references.append(project)
            for reference in references:
                if reference in by_id and reference not in included:
                    pending.append(reference)

        # A relation is only portable when both endpoints are included.
        selected_by_id = {
            str(entity.get("id")): entity for entity in included.values()
            if entity.get("type") != "proposal"
        }
        changed = True
        while changed:
            changed = False
            available_ids = set(selected_by_id)
            for entity_id, entity in list(selected_by_id.items()):
                sanitized = self._sanitize_entity(entity, available_ids, include_private)
                if sanitized is None:
                    selected_by_id.pop(entity_id)
                    self._record_excluded(excluded, excluded_keys, entity_id, "required_reference_not_available_after_visibility_filter")
                    changed = True
                elif sanitized != entity:
                    selected_by_id[entity_id] = sanitized
                    changed = True
        selected = sorted(selected_by_id.values(),
                          key=lambda item: (str(item.get("type")), str(item.get("id"))))
        files: dict[str, bytes] = {}
        for entity in selected:
            entity_type, entity_id = str(entity["type"]), str(entity["id"])
            path = self.store.entity_path(entity_type, entity_id)
            files[f"knowledge/{entity_type}/{path.name}"] = yaml.safe_dump(
                entity, allow_unicode=True, sort_keys=False
            ).encode("utf-8")
            if entity_type == "paper":
                notes_visibility = entity.get("notes_visibility", "private")
                markdown = path.with_name("paper.md")
                if markdown.exists() and (notes_visibility in {"shared", "public"} or include_private):
                    files[f"knowledge/paper/{entity_id}/paper.md"] = markdown.read_bytes()
                elif markdown.exists() and notes_visibility == "private":
                    self._record_excluded(excluded, excluded_keys, f"{entity_id}/paper.md", "private_researcher_notes")
                attachments = path.parent / "attachments"
                if attachments.exists() and (entity.get("visibility", "shared") in {"shared", "public"} or include_private):
                    for attachment in attachments.iterdir():
                        if attachment.is_file() and attachment.suffix.casefold() in {".pdf", ".txt"}:
                            relative = f"knowledge/paper/{entity_id}/attachments/{attachment.name}"
                            files[relative] = attachment.read_bytes()
        selected_run_ids = {
            str(run_id)
            for entity in selected if entity.get("type") in {"idea", "hypothesis"}
            for run_id in (entity.get("experiments", []) or [])
        }
        if selected_run_ids and not experiment_archive:
            raise ValueError(
                "Selected ideas/hypotheses reference ReMgu runs; include experiment_archive to make the exchange self-contained"
            )
        if experiment_archive:
            source = Path(experiment_archive)
            if not source.is_file():
                raise FileNotFoundError(source)
            if source.stat().st_size > self.MAX_BUNDLE_BYTES:
                raise ValueError("Experiment archive exceeds the configured size limit")
            experiment_content = source.read_bytes()
            if person or project or paper or since:
                experiment_content = self._filter_experiment_archive(experiment_content, selected_run_ids)
                if not selected_run_ids:
                    self._record_excluded(excluded, excluded_keys, "experiments", "no_idea_or_hypothesis_run_links_for_addressed_archive")
                else:
                    included_runs = self._run_ids_from_archive(experiment_content)
                    missing_runs = selected_run_ids - included_runs
                    if missing_runs:
                        raise ValueError("Experiment archive is missing linked runs: " + ", ".join(sorted(missing_runs)))
            if experiment_content:
                files["experiments/research-archive.zip"] = experiment_content
        manifest = {
            "format": "remgu-research-exchange", "format_version": self.FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(), "recipient": recipient,
            "filters": {"person": person, "project": project, "paper": paper, "since": since,
                        "include_private": include_private},
            "entity_count": len(selected), "included_entities": [f"{item['type']}:{item['id']}" for item in selected],
            "excluded": excluded,
            "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())},
        }
        files["manifest.yaml"] = yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False).encode("utf-8")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        try:
            with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, data in sorted(files.items()):
                    archive.writestr(name, data)
            temporary.replace(destination)
        finally:
            if temporary.exists():
                temporary.unlink()
        return destination

    def import_bundle(self, source: str | Path, dry_run: bool = False) -> dict[str, Any]:
        """Validate all bundle content before merging new entities or recording conflicts.
        
        Args:
            source: source value used by this operation.
            dry_run: dry run value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: validate all bundle content before merging new entities or recording conflicts.
        """
        source_path = Path(source)
        if source_path.stat().st_size > self.MAX_BUNDLE_BYTES:
            raise ValueError("Research Exchange bundle exceeds the configured size limit")
        with zipfile.ZipFile(source_path, "r") as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Research Exchange ZIP contains duplicate member paths")
            if len(names) > self.MAX_FILES:
                raise ValueError("Research Exchange bundle contains too many files")
            if len(names) != len(set(names)):
                raise ValueError("Exchange archive contains duplicate paths")
            for name in names:
                self._validate_archive_path(name)
            if "manifest.yaml" not in names:
                raise ValueError("Exchange manifest is missing")
            if any(info.file_size > self.MAX_BUNDLE_BYTES for info in archive.infolist()):
                raise ValueError("Research Exchange member exceeds the size limit")
            if sum(info.file_size for info in archive.infolist()) > self.MAX_BUNDLE_BYTES:
                raise ValueError("Uncompressed Research Exchange bundle exceeds the size limit")
            if archive.testzip() is not None:
                raise ValueError("Research Exchange ZIP CRC validation failed")
            manifest = yaml.safe_load(archive.read("manifest.yaml")) or {}
            if manifest.get("format") != "remgu-research-exchange" or manifest.get("format_version") != self.FORMAT_VERSION:
                raise ValueError("Unsupported exchange format or version")
            file_manifest = manifest.get("files")
            if not isinstance(file_manifest, dict):
                raise ValueError("Exchange manifest has no file checksums")
            if set(file_manifest) != set(names) - {"manifest.yaml"}:
                raise ValueError("Manifest file list does not match ZIP contents")
            payloads: dict[str, bytes] = {}
            total = 0
            for name, expected in file_manifest.items():
                info = archive.getinfo(name)
                if info.file_size > self.MAX_BUNDLE_BYTES:
                    raise ValueError(f"Bundle member exceeds size limit: {name}")
                data = archive.read(name)
                total += len(data)
                if total > self.MAX_BUNDLE_BYTES:
                    raise ValueError("Uncompressed Research Exchange bundle exceeds the size limit")
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f"Checksum mismatch: {name}")
                payloads[name] = data
        plan: dict[str, Any] = {"created": [], "unchanged": [], "conflicts": [],
                                "proposals": [], "invalid": [], "experiments": [],
                                "excluded": manifest.get("excluded", [])}
        records: list[dict[str, Any]] = []
        paper_markdown: dict[str, bytes] = {}
        paper_attachments: dict[str, bytes] = {}
        experiment_payloads: dict[str, bytes] = {}
        for name, data in payloads.items():
            if name.startswith("knowledge/paper/") and name.endswith("/paper.md"):
                paper_markdown[name.split("/")[2]] = data
                continue
            if name.startswith("knowledge/paper/") and "/attachments/" in name:
                parts = PurePosixPath(name).parts
                if len(parts) != 5 or parts[4] not in {"source.pdf", "source.txt"}:
                    plan["invalid"].append(f"Unexpected paper attachment path: {name}")
                else:
                    paper_attachments[f"{parts[2]}/{parts[4]}"] = data
                continue
            if name.startswith("experiments/"):
                if name != "experiments/research-archive.zip":
                    plan["invalid"].append(f"Unexpected experiment payload: {name}")
                    continue
                experiment_payloads[name] = data
                plan["experiments"].append(name)
                continue
            if not name.startswith("knowledge/") or not name.endswith(".yaml"):
                plan["invalid"].append(f"Unexpected bundle file: {name}")
                continue
            try:
                entity = yaml.safe_load(data)
                if not isinstance(entity, dict) or not entity.get("id") or not entity.get("type"):
                    raise ValueError("missing id/type")
                parts = PurePosixPath(name).parts
                expected_filename = f"{self.store.safe_id(str(entity['id']))}.yaml"
                if len(parts) != 3 or parts[1] != str(entity["type"]) or parts[2] != expected_filename:
                    raise ValueError("entity type/ID does not match its archive path")
                for message in self.registry.validate_entity(entity):
                    raise ValueError(message)
                records.append(entity)
                existing = self.store.get(str(entity["type"]), str(entity["id"]))
                label = f"{entity['type']}:{entity['id']}"
                if existing is None:
                    plan["created"].append(label)
                elif self._same_record(existing, entity):
                    plan["unchanged"].append(label)
                else:
                    plan["conflicts"].append(label)
            except Exception as exc:
                plan["invalid"].append(f"{name}: {exc}")
        if plan["invalid"]:
            raise ValueError("Invalid Research Exchange records: " + "; ".join(plan["invalid"]))
        if manifest.get("entity_count") != len(records):
            raise ValueError("Manifest entity_count does not match the number of knowledge records")
        declared_entities = manifest.get("included_entities")
        if declared_entities is not None:
            actual_entities = {f"{item.get('type')}:{item.get('id')}" for item in records}
            if set(declared_entities) != actual_entities:
                raise ValueError("Manifest included_entities does not match the knowledge records")
        include_private = bool((manifest.get("filters") or {}).get("include_private", False))
        if not include_private and any(item.get("visibility") == "private" for item in records):
            raise ValueError("Bundle contains private entities but does not declare include_private opt-in")
        for paper_id, content in paper_markdown.items():
            paper_record = next((item for item in records if item.get("type") == "paper" and item.get("id") == paper_id),
                                self.store.get("paper", paper_id))
            if paper_record and paper_record.get("notes_visibility", "private") == "private" and not include_private:
                raise ValueError(f"Bundle contains private researcher notes without include_private opt-in: {paper_id}")
        known_ids = {str(item.get("id")) for item in self.store.list()} | {str(item.get("id")) for item in records}
        paper_records = {str(item.get("id")): item for item in self.store.list("paper")}
        paper_records.update({str(item.get("id")): item for item in records if item.get("type") == "paper"})
        paper_ids = set(paper_records)
        for attachment_key, content in paper_attachments.items():
            paper_id, filename = attachment_key.split("/", 1)
            if paper_id not in paper_ids:
                raise ValueError(f"Attachment references missing paper {paper_id}")
            if paper_records[paper_id].get("visibility", "shared") == "private" and not include_private:
                raise ValueError(f"Private paper attachment cannot be imported without include_private opt-in: {paper_id}")
            if filename == "source.pdf" and not content.startswith(b"%PDF-"):
                raise ValueError(f"Invalid PDF attachment for paper {paper_id}")
            if filename == "source.txt":
                try:
                    content.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ValueError(f"Invalid UTF-8 extracted text for paper {paper_id}") from exc
        available_run_ids = {
            path.parent.name for path in (self.store.base_path / "runs").glob("*/run.yaml")
        }
        for content in experiment_payloads.values():
            available_run_ids.update(self._run_ids_from_archive(content))
        known_entities = {str(item.get("id")): item for item in self.store.list()}
        known_entities.update({str(item.get("id")): item for item in records})
        for entity in records:
            for field, target, expected_type in KnowledgeValidator._references(entity):
                if field in {"experiments", "run_id"} and entity.get("type") in {"idea", "hypothesis", "experiment"}:
                    if target not in available_run_ids:
                        raise ValueError(f"Entity {entity.get('id')} references missing ReMgu run {target}")
                    continue
                target_entity = known_entities.get(target)
                if target_entity is None:
                    raise ValueError(f"Unresolved reference in {entity.get('id')}: {field} -> {target}")
                if expected_type and target_entity.get("type") != expected_type:
                    raise ValueError(
                        f"Invalid typed reference in {entity.get('id')}: {field} -> {target} "
                        f"has type {target_entity.get('type')}, expected {expected_type}"
                    )
            if entity.get("type") == "relation":
                if entity.get("predicate") not in self.registry.PREDICATES:
                    raise ValueError(f"Unsupported relation predicate in {entity.get('id')}")
                if str(entity.get("source")) not in known_ids or str(entity.get("target")) not in known_ids:
                    raise ValueError(f"Unresolved relation endpoints in {entity.get('id')}")
                compatibility_errors = KnowledgeValidator._relation_compatibility_errors(entity, known_entities)
                if compatibility_errors:
                    raise ValueError(f"Invalid relation {entity.get('id')}: {'; '.join(compatibility_errors)}")
        for paper_id in paper_markdown:
            paper = next((item for item in records if item.get("type") == "paper" and item.get("id") == paper_id), None)
            if paper is None and self.store.get("paper", paper_id) is None:
                raise ValueError(f"Markdown references missing paper {paper_id}")
            if paper and paper.get("notes_visibility", "private") == "private" and not include_private:
                raise ValueError(f"Private researcher notes cannot be imported without include_private opt-in: {paper_id}")
        for paper_id, content in paper_markdown.items():
            paper_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
            if paper_path.exists() and paper_path.read_bytes() != content:
                digest = hashlib.sha256(f"{paper_id}:{hashlib.sha256(content).hexdigest()}".encode()).hexdigest()[:12]
                proposal_id = f"proposal-exchange-note-{digest}"
                plan["conflicts"].append(f"paper-markdown:{paper_id}")
                plan["proposals"].append(proposal_id)
        for data in experiment_payloads.values():
            self._validate_experiment_archive(data)
        if dry_run:
            return plan

        manager = ProposalManager(self.store)
        for entity in records:
            existing = self.store.get(str(entity["type"]), str(entity["id"]))
            if existing is None:
                self.store.save(entity)
            elif not self._same_record(existing, entity):
                digest = hashlib.sha256(f"{entity['type']}:{entity['id']}".encode()).hexdigest()[:12]
                proposal_id = f"proposal-exchange-{digest}"
                if self.store.get("proposal", proposal_id) is None:
                    manager.create({"id": proposal_id, "source": {"bundle": source_path.name},
                                    "payload": {"entities": [entity]},
                                    "conflict_with": f"{entity['type']}:{entity['id']}"})
        for paper_id, content in paper_markdown.items():
            paper_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
            if not paper_path.exists():
                paper_path.parent.mkdir(parents=True, exist_ok=True)
                paper_path.write_bytes(content)
            elif paper_path.read_bytes() != content:
                exchange_id = self.store.safe_id(source_path.stem)
                notes_dir = self.store.base_path / "imported_exchanges" / exchange_id / "notes"
                notes_dir.mkdir(parents=True, exist_ok=True)
                note_file = notes_dir / f"{self.store.safe_id(paper_id)}.md"
                note_file.write_bytes(content)
                digest = hashlib.sha256(f"{paper_id}:{hashlib.sha256(content).hexdigest()}".encode()).hexdigest()[:12]
                proposal_id = f"proposal-exchange-note-{digest}"
                if self.store.get("proposal", proposal_id) is None:
                    manager.create({
                        "id": proposal_id,
                        "source": {"type": "research_exchange", "bundle": source_path.name,
                                   "paper_id": paper_id},
                        "conflict_with": f"paper-markdown:{paper_id}",
                        "payload": {"paper_notes_revisions": [{
                            "id": f"paper-notes-revision-{digest}", "paper_id": paper_id,
                            "content_file": str(note_file.relative_to(self.store.base_path)),
                            "source_bundle": source_path.name,
                        }]},
                    })
        for key, content in paper_attachments.items():
            paper_id, filename = key.split("/", 1)
            if self.store.get("paper", paper_id) is None:
                raise ValueError(f"Attachment references missing paper {paper_id}")
            attachment_dir = self.store.entity_path("paper", paper_id).parent / "attachments"
            attachment_dir.mkdir(parents=True, exist_ok=True)
            target = attachment_dir / filename
            if filename == "source.pdf" and not content.startswith(b"%PDF-"):
                raise ValueError(f"Invalid PDF attachment for paper {paper_id}")
            if filename == "source.txt":
                try:
                    content.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise ValueError(f"Invalid UTF-8 extracted text for paper {paper_id}") from exc
            if not target.exists():
                target.write_bytes(content)
            elif target.read_bytes() != content:
                plan["conflicts"].append(f"paper-attachment:{paper_id}/{filename}")
        for content in experiment_payloads.values():
            self._import_experiment_archive(content, source_path.stem)
        return plan

    def _sanitize_entity(self, entity: dict[str, Any], included_ids: set[str],
                         include_private: bool) -> dict[str, Any] | None:
        """Remove links to excluded entities and prevent private content leaking through records.
        
        Args:
            entity: entity value used by this operation.
            included_ids: included ids value used by this operation.
            include_private: include private value used by this operation.
        
        Returns:
            dict[str, Any] | None: The dict[str, Any] | None produced by this operation: remove links to excluded entities and prevent private content leaking through records.
        """
        from copy import deepcopy
        result = deepcopy(entity)
        entity_type = str(result.get("type", ""))
        list_fields = set(self.REFERENCE_FIELDS) | {
            "concepts", "methods", "architectures", "formulas", "datasets",
            "metrics", "results", "evidence",
        }
        for field in list_fields:
            if field == "experiments" and entity_type in {"idea", "hypothesis"}:
                continue
            value = result.get(field)
            if value is None:
                continue
            if isinstance(value, str):
                # A legacy paper.comments scalar is researcher-owned content.
                if field == "comments" and entity_type == "paper" and not include_private:
                    result.pop(field, None)
                elif value not in included_ids and not (
                    field == "comments" and entity_type == "paper" and include_private
                ):
                    result.pop(field, None)
            elif isinstance(value, list):
                retained = []
                for item in value:
                    if isinstance(item, str):
                        if item in included_ids or (field == "experiments" and entity_type == "hypothesis"):
                            retained.append(item)
                    elif isinstance(item, dict):
                        ids = [str(v) for k, v in item.items()
                               if (k == "id" or k.endswith("_id")) and v is not None]
                        if not ids or all(ref in included_ids for ref in ids):
                            retained.append(item)
                    else:
                        retained.append(item)
                result[field] = retained
            elif isinstance(value, dict):
                ids = [str(v) for k, v in value.items()
                       if (k == "id" or k.endswith("_id")) and v is not None]
                if ids and not all(ref in included_ids for ref in ids):
                    result.pop(field, None)
        for field in ("paper_id", "project_id", "author_id", "person_id", "metric_id", "dataset_id"):
            target = result.get(field)
            if target and str(target) not in included_ids:
                if field == "paper_id" and entity_type == "claim":
                    return None
                result.pop(field, None)
        source = result.get("source")
        if isinstance(source, dict):
            for field in ("paper_id", "person_id", "project_id"):
                if source.get(field) and str(source[field]) not in included_ids:
                    source.pop(field, None)
            result["source"] = source
        applies = result.get("applies_to")
        if isinstance(applies, dict):
            for field in ("people", "projects", "related_ideas"):
                if isinstance(applies.get(field), list):
                    applies[field] = [value for value in applies[field] if str(value) in included_ids]
        provenance = result.get("provenance")
        if isinstance(provenance, dict) and provenance.get("source_type") == "paper":
            if str(provenance.get("source_id", "")) not in included_ids:
                provenance.pop("source_id", None)
        if entity_type == "relation" and (
            str(result.get("source")) not in included_ids or str(result.get("target")) not in included_ids
        ):
            return None
        if self.registry.validate_entity(result):
            return None
        return result

    @staticmethod
    def _run_ids_from_archive(content: bytes) -> set[str]:
        """Read run identifiers from a nested ReMgu archive without extracting files.
        
        Args:
            content: Content supplied to the operation.
        
        Returns:
            set[str]: The set[str] produced by this operation: read run identifiers from a nested ReMgu archive without extracting files.
        """
        if not content:
            return set()
        with zipfile.ZipFile(io.BytesIO(content), "r") as archive:
            return {
                PurePosixPath(name).parts[2]
                for name in archive.namelist()
                if name.startswith("research-archive/runs/") and len(PurePosixPath(name).parts) == 4
                and PurePosixPath(name).name == "run.yaml"
            }

    @classmethod
    def _reference_ids(cls, entity: dict[str, Any]) -> list[str]:
        """Collect direct and nested IDs only from schema-defined reference fields.
        
        Args:
            entity: entity value used by this operation.
        
        Returns:
            list[str]: The list[str] produced by this operation: collect direct and nested IDs only from schema-defined reference fields.
        """
        references: set[str] = set()
        direct_fields = set(cls.REFERENCE_FIELDS) | {
            "paper_id", "project_id", "author_id", "person_id", "method_id",
            "architecture_id", "formula_id", "dataset_id", "metric_id",
            "result_id", "concept_id", "idea_id", "source", "target",
        }
        for field in direct_fields:
            if field not in entity:
                continue
            if field == "experiments" and entity.get("type") in {"idea", "hypothesis"}:
                continue
            cls._collect_reference_ids(entity[field], references, field, direct_fields)
        applies = entity.get("applies_to")
        if isinstance(applies, dict):
            cls._collect_reference_ids(applies, references, "applies_to", direct_fields)
        source = entity.get("source")
        if isinstance(source, dict):
            cls._collect_reference_ids(source, references, "source", direct_fields)
        provenance = entity.get("provenance")
        if isinstance(provenance, dict) and provenance.get("source_type") == "paper":
            cls._collect_reference_ids(provenance.get("source_id"), references,
                                       "source_id", direct_fields)
        return sorted(references)

    def _filter_experiment_archive(self, content: bytes, selected_runs: set[str]) -> bytes:
        """Keep only explicitly linked run files in a recipient-specific exchange bundle.
        
        Args:
            content: Content supplied to the operation.
            selected_runs: selected runs value used by this operation.
        
        Returns:
            bytes: The bytes produced by this operation: keep only explicitly linked run files in a recipient-specific exchange bundle.
        """
        if not selected_runs:
            return b""
        output = io.BytesIO()
        allowed_names = {"run.yaml", "params.yaml", "metrics.csv", "samples.jsonl"}
        with zipfile.ZipFile(io.BytesIO(content), "r") as source, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
            for name in source.namelist():
                pure = PurePosixPath(name)
                if (name.startswith("research-archive/runs/") and len(pure.parts) == 4
                        and pure.parts[2] in selected_runs and pure.parts[3] in allowed_names):
                    target.writestr(name, source.read(name))
        return output.getvalue()

    @staticmethod
    def _record_excluded(excluded: list[dict[str, str]], excluded_keys: set[tuple[str, str]],
                         entity_id: str, reason: str) -> None:
        """Record one exclusion reason once in the exchange manifest.
        
        Args:
            excluded: excluded value used by this operation.
            excluded_keys: excluded keys value used by this operation.
            entity_id: entity id value used by this operation.
            reason: reason value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        key = (entity_id, reason)
        if key not in excluded_keys:
            excluded_keys.add(key)
            excluded.append({"id": entity_id, "reason": reason})

    @staticmethod
    def _permitted(entity: dict[str, Any], person: str | None, project: str | None,
                   paper: str | None, since: str | None,
                   include_private: bool) -> tuple[bool, str]:
        """Apply visibility, recipient and update-time rules to an entity.
        
        Args:
            entity: entity value used by this operation.
            person: person value used by this operation.
            project: project value used by this operation.
            paper: Publication record being processed.
            since: since value used by this operation.
            include_private: include private value used by this operation.
        
        Returns:
            tuple[bool, str]: The tuple[bool, str] produced by this operation: apply visibility, recipient and update-time rules to an entity.
        """
        entity_id = str(entity.get("id", ""))
        entity_type = str(entity.get("type", ""))
        visibility = entity.get("visibility", "shared")
        if visibility not in {"private", "shared", "public"}:
            return False, "invalid_visibility"
        if visibility == "private" and not include_private:
            return False, "private_visibility"
        if since and str(entity.get("updated_at", entity.get("created_at", ""))) < since:
            return False, "outside_since_filter"
        if paper and entity_type == "paper" and entity_id != paper:
            return False, "outside_paper_filter"
        applies = entity.get("applies_to", {}) or {}
        people = applies.get("people", []) if isinstance(applies, dict) else []
        projects = applies.get("projects", []) if isinstance(applies, dict) else []
        if person and visibility == "shared" and entity_type in {"idea", "hypothesis", "comment"}:
            if person not in people and person not in (entity.get("shared_with", []) or []):
                return False, "not_shared_with_recipient"
        if person and people and person not in people and entity_type in {"idea", "hypothesis", "comment"}:
            return False, "not_applicable_to_recipient"
        if project and projects and project not in projects and entity_type in {"idea", "hypothesis", "comment"}:
            return False, "not_applicable_to_project"
        if person and entity_type == "person" and entity_id != person:
            return False, "different_person"
        return True, ""

    @staticmethod
    def _collect_reference_ids(value: Any, result: set[str], key: str = "",
                               direct_fields: set[str] | None = None) -> None:
        """Walk typed references without treating arbitrary prose strings as IDs.
        
        Args:
            value: value value used by this operation.
            result: result value used by this operation.
            key: key value used by this operation. Optional; defaults to the configured value.
            direct_fields: direct fields value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        fields = direct_fields or set()
        if isinstance(value, dict):
            for nested_key, nested_value in value.items():
                if nested_key == "id" or nested_key in fields or nested_key.endswith("_id"):
                    if isinstance(nested_value, (str, int)) and str(nested_value).strip():
                        result.add(str(nested_value))
                    else:
                        ResearchExchange._collect_reference_ids(nested_value, result, nested_key, fields)
                else:
                    ResearchExchange._collect_reference_ids(nested_value, result, nested_key, fields)
        elif isinstance(value, list):
            reference_list_fields = fields | {
                "people", "projects", "related_ideas", "related_papers", "concept_ids",
                "broader", "narrower", "related_concepts", "related_methods", "claims",
                "comments", "ideas", "hypotheses", "concepts", "instances", "methods",
                "algorithms", "architectures", "operators", "formulas", "datasets",
                "metrics", "results", "evidence", "relations", "papers", "participants",
                "members", "related_people", "related_projects",
            }
            for item in value:
                if key in reference_list_fields and isinstance(item, (str, int)):
                    result.add(str(item))
                else:
                    ResearchExchange._collect_reference_ids(item, result, key, fields)
        elif key in fields and isinstance(value, (str, int)) and str(value).strip():
            result.add(str(value))

    @staticmethod
    def _validate_archive_path(name: str) -> None:
        """Reject absolute, traversal, drive-prefixed and empty ZIP member paths.
        
        Args:
            name: name value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        pure = PurePosixPath(name)
        if not name or pure.is_absolute() or ".." in pure.parts or "\\" in name or ":" in pure.parts[0]:
            raise ValueError(f"Unsafe path in exchange archive: {name}")

    def _validate_experiment_archive(self, content: bytes) -> None:
        """Validate nested experiment ZIP structure before any import is committed.
        
        Args:
            content: Content supplied to the operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if len(content) > self.MAX_BUNDLE_BYTES:
            raise ValueError("Nested experiment archive exceeds the size limit")
        with zipfile.ZipFile(io.BytesIO(content), "r") as nested:
            nested_names = nested.namelist()
            if len(nested_names) != len(set(nested_names)):
                raise ValueError("Nested experiment archive contains duplicate member paths")
            if len(nested_names) > self.MAX_FILES:
                raise ValueError("Nested experiment archive contains too many files")
            if sum(item.file_size for item in nested.infolist()) > self.MAX_BUNDLE_BYTES:
                raise ValueError("Nested experiment archive expands beyond the size limit")
            if nested.testzip() is not None:
                raise ValueError("Nested experiment archive CRC validation failed")
            for name in nested.namelist():
                self._validate_archive_path(name)

    def _import_experiment_archive(self, content: bytes, exchange_name: str) -> None:
        """Import non-conflicting run files and preserve the original nested archive.
        
        Args:
            content: Content supplied to the operation.
            exchange_name: exchange name value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        exchange_name = self.store.safe_id(exchange_name)
        inbox = self.store.base_path / "imported_exchanges" / exchange_name / "experiments"
        inbox.mkdir(parents=True, exist_ok=True)
        archive_copy = inbox / "research-archive.zip"
        if not archive_copy.exists():
            archive_copy.write_bytes(content)
        with zipfile.ZipFile(io.BytesIO(content), "r") as nested:
            for name in nested.namelist():
                pure = PurePosixPath(name)
                if not name.startswith("research-archive/runs/") or not name.endswith(
                    ("run.yaml", "params.yaml", "metrics.csv", "samples.jsonl")
                ):
                    continue
                if len(pure.parts) != 4:
                    continue
                run_id, filename = pure.parts[2], pure.parts[3]
                content_bytes = nested.read(name)
                run_destination = self.store.base_path / "runs" / run_id
                target = run_destination / filename
                if not target.exists():
                    run_destination.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content_bytes)
                elif target.read_bytes() != content_bytes:
                    inbox.mkdir(parents=True, exist_ok=True)
                    (inbox / f"{run_id}-{filename}").write_bytes(content_bytes)

    @staticmethod
    def _same_record(left: dict[str, Any], right: dict[str, Any]) -> bool:
        """Compare records while ignoring local update timestamps.
        
        Args:
            left: left value used by this operation.
            right: right value used by this operation.
        
        Returns:
            bool: The bool produced by this operation: compare records while ignoring local update timestamps.
        """
        left_copy, right_copy = dict(left), dict(right)
        left_copy.pop("updated_at", None)
        right_copy.pop("updated_at", None)
        return left_copy == right_copy

# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Safe, idempotent exchange bundles for knowledge and existing experiment archives."""
from __future__ import annotations
import hashlib, json, zipfile, tempfile, shutil, io
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
import yaml
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.proposal_manager import ProposalManager


class ResearchExchange:
    """Create and import self-contained ZIP bundles without destructive merges."""

    FORMAT_VERSION = 1

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind exchange operations to a knowledge store."""
        self.store = store

    def export(self, output: str | Path, person: str | None = None, project: str | None = None,
               recipient: str | None = None, paper: str | None = None, since: str | None = None,
               include_private: bool = False, experiment_archive: str | Path | None = None) -> Path:
        """Export filtered knowledge and optionally an existing ReMgu experiment archive."""
        destination = Path(output)
        if destination.exists():
            raise FileExistsError(f"Exchange bundle already exists: {destination}")
        selected = []
        excluded: list[dict[str, str]] = []
        for entity in self.store.list():
            visibility = entity.get("visibility", "shared")
            if visibility == "private" and not include_private:
                excluded.append({"id": str(entity.get("id")), "reason": "private"})
                continue
            if visibility not in {"private", "shared", "public"}:
                excluded.append({"id": str(entity.get("id")), "reason": "invalid_visibility"})
                continue
            if person and visibility == "shared":
                applies_for_person = person in (entity.get("applies_to", {}) or {}).get("people", [])
                explicitly_shared = person in (entity.get("shared_with", []) or [])
                if not applies_for_person and not explicitly_shared:
                    excluded.append({"id": str(entity.get("id")), "reason": "not_shared_with_recipient"})
                    continue
            if paper and entity.get("type") == "paper" and entity.get("id") != paper:
                continue
            if since and str(entity.get("updated_at", entity.get("created_at", ""))) < since:
                continue
            applies = entity.get("applies_to", {}) or {}
            people = applies.get("people", []) if isinstance(applies, dict) else []
            projects = applies.get("projects", []) if isinstance(applies, dict) else []
            if person and entity.get("type") in {"idea", "hypothesis", "comment"} and people and person not in people:
                continue
            if project and projects and project not in projects:
                continue
            if person and entity.get("type") == "person" and entity.get("id") != person:
                continue
            selected.append(entity)
        selected_ids = {str(item.get("id")) for item in selected}
        selected = [item for item in selected if item.get("type") != "relation" or
                    (str(item.get("source")) in selected_ids and str(item.get("target")) in selected_ids)]
        files: dict[str, bytes] = {}
        for entity in selected:
            entity_type, entity_id = str(entity["type"]), str(entity["id"])
            path = self.store.entity_path(entity_type, entity_id)
            files[f"knowledge/{entity_type}/{path.name}"] = path.read_bytes()
            if entity_type == "paper" and entity.get("notes_visibility") in {"shared", "public"}:
                md = path.with_name("paper.md")
                if md.exists():
                    files[f"knowledge/paper/{entity_id}/paper.md"] = md.read_bytes()
        if experiment_archive:
            source = Path(experiment_archive)
            if not source.is_file():
                raise FileNotFoundError(source)
            files["experiments/research-archive.zip"] = source.read_bytes()
        manifest = {"format": "remgu-research-exchange", "format_version": self.FORMAT_VERSION,
                    "created_at": datetime.now(timezone.utc).isoformat(), "recipient": recipient,
                    "filters": {"person": person, "project": project, "paper": paper, "since": since},
                    "entity_count": len(selected), "excluded": excluded, "files": {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())}}
        files["manifest.yaml"] = yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False).encode()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(files.items()):
                archive.writestr(name, data)
        temporary.replace(destination)
        return destination

    def import_bundle(self, source: str | Path, dry_run: bool = False) -> dict[str, Any]:
        """Verify a bundle and merge new independent entities; conflicts become proposals."""
        source_path = Path(source)
        with zipfile.ZipFile(source_path, "r") as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Exchange archive contains duplicate paths")
            for name in names:
                pure = PurePosixPath(name)
                if pure.is_absolute() or ".." in pure.parts:
                    raise ValueError(f"Unsafe path in exchange archive: {name}")
            if "manifest.yaml" not in names:
                raise ValueError("Exchange manifest is missing")
            manifest = yaml.safe_load(archive.read("manifest.yaml")) or {}
            if manifest.get("format") != "remgu-research-exchange" or manifest.get("format_version") != self.FORMAT_VERSION:
                raise ValueError("Unsupported exchange format or version")
            payloads = {}
            for name, expected in (manifest.get("files") or {}).items():
                if name not in names:
                    raise ValueError(f"Bundle file is missing: {name}")
                data = archive.read(name)
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f"Checksum mismatch: {name}")
                payloads[name] = data
        plan = {"created": [], "unchanged": [], "conflicts": [], "invalid": [], "experiments": []}
        records = []
        paper_markdown: dict[str, bytes] = {}
        experiment_payloads: dict[str, bytes] = {}
        for name, data in payloads.items():
            if name.startswith("knowledge/paper/") and name.endswith("/paper.md"):
                paper_markdown[name.split("/")[2]] = data
                continue
            if name.startswith("experiments/"):
                plan["experiments"].append(name)
                experiment_payloads[name] = data
                continue
            if not name.startswith("knowledge/") or not name.endswith(".yaml"):
                continue
            try:
                entity = yaml.safe_load(data)
                if not isinstance(entity, dict) or not entity.get("id") or not entity.get("type"):
                    raise ValueError("missing id/type")
                records.append(entity)
                existing = self.store.get(str(entity["type"]), str(entity["id"]))
                if existing is None:
                    plan["created"].append(f"{entity['type']}:{entity['id']}")
                elif self._same_record(existing, entity):
                    plan["unchanged"].append(f"{entity['type']}:{entity['id']}")
                else:
                    plan["conflicts"].append(f"{entity['type']}:{entity['id']}")
            except Exception as exc:
                plan["invalid"].append(f"{name}: {exc}")
        if plan["invalid"]:
            raise ValueError("Invalid knowledge records: " + "; ".join(plan["invalid"]))
        known_ids = {str(item.get("id")) for item in self.store.list()} | {str(item.get("id")) for item in records}
        for entity in records:
            for field in ("concept_ids", "related_papers", "related_ideas", "experiments", "claims", "comments", "ideas", "hypotheses", "broader", "narrower"):
                for target in entity.get(field, []) or []:
                    if str(target) not in known_ids:
                        raise ValueError(f"Unresolved reference in {entity.get('id')}: {field} -> {target}")
            if entity.get("type") == "relation" and (str(entity.get("source")) not in known_ids or str(entity.get("target")) not in known_ids):
                raise ValueError(f"Unresolved relation endpoints in {entity.get('id')}")
        if dry_run:
            return plan
        manager = ProposalManager(self.store)
        for entity in records:
            existing = self.store.get(str(entity["type"]), str(entity["id"]))
            if existing is None:
                self.store.save(entity)
            elif not self._same_record(existing, entity):
                proposal_id = f"proposal-exchange-{entity['type']}-{entity['id']}"
                if self.store.get("proposal", proposal_id) is None:
                    manager.create({"id": proposal_id, "source": {"bundle": source_path.name},
                                    "payload": entity, "conflict_with": f"{entity['type']}:{entity['id']}"})
        for paper_id, content in paper_markdown.items():
            paper = self.store.get("paper", paper_id)
            if paper is not None:
                paper_path = self.store.entity_path("paper", paper_id).with_name("paper.md")
                if not paper_path.exists():
                    paper_path.write_bytes(content)
        if experiment_payloads:
            destination = self.store.base_path / "imported_exchanges" / source_path.stem / "experiments"
            destination.mkdir(parents=True, exist_ok=True)
            for name, content in experiment_payloads.items():
                nested = zipfile.ZipFile(io.BytesIO(content), "r")
                existing_run_dirs = {PurePosixPath(item).parts[2]: (self.store.base_path / "runs" / PurePosixPath(item).parts[2]).exists()
                                     for item in nested.namelist()
                                     if item.startswith("research-archive/runs/") and len(PurePosixPath(item).parts) >= 3}
                for nested_name in nested.namelist():
                    pure = PurePosixPath(nested_name)
                    if pure.is_absolute() or ".." in pure.parts:
                        raise ValueError(f"Unsafe path in nested experiment archive: {nested_name}")
                    if not nested_name.startswith("research-archive/runs/") or not nested_name.endswith(("run.yaml", "params.yaml", "metrics.csv", "samples.jsonl")):
                        continue
                    parts = pure.parts
                    if len(parts) != 4:
                        continue
                    run_id, filename = parts[2], parts[3]
                    run_destination = self.store.base_path / "runs" / run_id
                    content_bytes = nested.read(nested_name)
                    target = run_destination / filename
                    if existing_run_dirs.get(run_id, False):
                        (destination / f"{run_id}-{filename}").write_bytes(content_bytes)
                    elif not target.exists():
                        run_destination.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(content_bytes)
                    elif target.read_bytes() == content_bytes:
                        continue
                    else:
                        (destination / f"{run_id}-{filename}").write_bytes(content_bytes)
                nested.close()
        return plan

    @staticmethod
    def _same_record(left: dict[str, Any], right: dict[str, Any]) -> bool:
        """Compare records while ignoring local update timestamps."""
        left_copy, right_copy = dict(left), dict(right)
        left_copy.pop("updated_at", None)
        right_copy.pop("updated_at", None)
        return left_copy == right_copy

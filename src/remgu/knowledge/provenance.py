# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Auditable provenance and expert assessment records."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any
import json
import re
import uuid
import yaml


class ExpertAssessmentManager:
    """Store expert assessments with evidence coordinates and a tamper-evident audit chain."""

    STATUSES = {"draft", "submitted", "under_review", "verified", "rejected", "superseded"}

    @staticmethod
    def _timestamp() -> str:
        """Timestamp.
        
        Returns:
            str: The str produced by this operation: timestamp.
        """
        return datetime.now(timezone.utc).isoformat()

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Init.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.root = Path(base_path) / "discovery" / "assessments"

    @staticmethod
    def _safe_id(value: str) -> str:
        """Safe id.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str: The str produced by this operation: safe id.
        """
        normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip()).strip(".-")
        if not normalized or normalized in {".", ".."}:
            raise ValueError("Invalid assessment ID")
        return normalized

    def create(self, subject_id: str, author: str, rating: int, rationale: str, *,
               context: str = "", evidence: list[dict[str, Any]] | None = None,
               status: str = "submitted", assessment_id: str | None = None,
               expert_signature: str | None = None) -> dict[str, Any]:
        """Create.
        
        Args:
            subject_id: subject id value used by this operation.
            author: author value used by this operation.
            rating: rating value used by this operation.
            rationale: rationale value used by this operation.
            context: context value used by this operation.
            evidence: evidence value used by this operation.
            status: status value used by this operation.
            assessment_id: assessment id value used by this operation.
            expert_signature: expert signature value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: create.
        """
        if not subject_id.strip() or not author.strip() or not rationale.strip():
            raise ValueError("subject_id, author and rationale are required")
        if not 1 <= rating <= 5:
            raise ValueError("rating must be between 1 and 5")
        if status not in self.STATUSES:
            raise ValueError(f"Unsupported assessment status: {status}")
        normalized_evidence = [self._validate_fragment(fragment) for fragment in (evidence or [])]
        self.root.mkdir(parents=True, exist_ok=True)
        item = {"id": self._safe_id(assessment_id or str(uuid.uuid4())), "subject_id": subject_id,
                "author": author, "rating": rating, "rationale": rationale,
                "context": context, "evidence": normalized_evidence, "status": status,
                "expert_signature": expert_signature, "created_at": self._timestamp(),
                "updated_at": self._timestamp()}
        self._write(item)
        self._append_event(item["id"], {"action": "created", "actor": author,
                                         "status": status, "rating": rating,
                                         "expert_signature": expert_signature})
        return item

    @staticmethod
    def _validate_fragment(fragment: dict[str, Any]) -> dict[str, Any]:
        """Validate fragment.
        
        Args:
            fragment: fragment value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: validate fragment.
        """
        if not isinstance(fragment, dict) or not fragment.get("source_id") or not fragment.get("quote"):
            raise ValueError("Each evidence fragment requires source_id and quote")
        result = dict(fragment)
        for field in ("page", "pdf_page"):
            if result.get(field) is not None and (not isinstance(result[field], int) or result[field] < 1):
                raise ValueError(f"{field} must be a positive 1-based page number")
        start, end = result.get("char_start"), result.get("char_end")
        if (start is None) != (end is None):
            raise ValueError("char_start and char_end must be supplied together")
        if start is not None and (not isinstance(start, int) or not isinstance(end, int)
                                  or start < 0 or end <= start):
            raise ValueError("Evidence character range must satisfy 0 <= char_start < char_end")
        return result

    def update_status(self, assessment_id: str, status: str, reviewer: str, *,
                      reviewer_signature: str | None = None, note: str | None = None) -> dict[str, Any]:
        """Update status.
        
        Args:
            assessment_id: assessment id value used by this operation.
            status: status value used by this operation.
            reviewer: reviewer value used by this operation.
            reviewer_signature: reviewer signature value used by this operation.
            note: note value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: update status.
        """
        if status not in self.STATUSES:
            raise ValueError(f"Unsupported assessment status: {status}")
        if not reviewer.strip():
            raise ValueError("reviewer is required")
        safe_id = self._safe_id(assessment_id)
        path = self.root / f"{safe_id}.yaml"
        if not path.is_file():
            raise KeyError(assessment_id)
        item = yaml.safe_load(path.read_text(encoding="utf-8"))
        previous = item["status"]
        item["status"] = status
        item["reviewed_by"] = reviewer
        item["reviewer_signature"] = reviewer_signature
        item["review_note"] = note
        item["updated_at"] = self._timestamp()
        self._write(item)
        self._append_event(safe_id, {"action": "status_changed", "actor": reviewer,
                                     "from": previous, "to": status,
                                     "reviewer_signature": reviewer_signature, "note": note})
        return item

    def history(self, assessment_id: str, *, verify: bool = True) -> list[dict[str, Any]]:
        """History.
        
        Args:
            assessment_id: assessment id value used by this operation.
            verify: verify value used by this operation.
        
        Returns:
            list[dict[str, Any]]: The list[dict[str, Any]] produced by this operation: history.
        """
        path = self.root / f"{self._safe_id(assessment_id)}.jsonl"
        if not path.exists():
            return []
        events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        previous = "0" * 64
        for event in events:
            digest = event.pop("event_hash", None)
            if event.get("previous_hash") != previous:
                raise ValueError("Assessment audit chain is broken")
            expected = sha256(json.dumps(event, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()
            if verify and digest != expected:
                raise ValueError("Assessment audit event hash mismatch")
            event["event_hash"] = digest
            previous = digest or ""
        return events

    def _append_event(self, assessment_id: str, payload: dict[str, Any]) -> None:
        """Append event.
        
        Args:
            assessment_id: assessment id value used by this operation.
            payload: payload value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        path = self.root / f"{self._safe_id(assessment_id)}.jsonl"
        previous_events = self.history(assessment_id) if path.exists() else []
        previous = previous_events[-1]["event_hash"] if previous_events else "0" * 64
        event = {"assessment_id": assessment_id, "timestamp": self._timestamp(),
                 "previous_hash": previous, **payload}
        event["event_hash"] = sha256(json.dumps(event, sort_keys=True, ensure_ascii=False,
                                                 separators=(",", ":")).encode("utf-8")).hexdigest()
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")

    def _write(self, item: dict[str, Any]) -> None:
        """Write.
        
        Args:
            item: item value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        path = self.root / f"{self._safe_id(item['id'])}.yaml"
        temp = path.with_suffix(".tmp")
        temp.write_text(yaml.safe_dump(item, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temp.replace(path)

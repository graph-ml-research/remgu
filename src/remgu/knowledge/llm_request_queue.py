# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Persistent queue for LLM requests and retryable failures."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import re
import yaml


class LLMRequestQueue:
    """Persist each request before execution so restarts do not lose work."""

    STATUSES = {"pending", "running", "completed", "failed", "waiting_for_quota", "cancelled"}

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Initialize the queue below the existing research root."""
        self.root = Path(base_path) / "knowledge" / "llm" / "requests"

    def _path(self, request_id: str) -> Path:
        """Return a safe YAML path for one request identifier."""
        if not re.fullmatch(r"llm-request-[0-9]{3,}", request_id):
            raise ValueError(f"Invalid LLM request ID: {request_id}")
        return self.root / f"{request_id}.yaml"

    def enqueue(self, provider: str, model: str, task: str, payload: dict[str, Any]) -> str:
        """Persist a new pending request and return its stable ID."""
        self.root.mkdir(parents=True, exist_ok=True)
        number = len(list(self.root.glob("llm-request-*.yaml"))) + 1
        request_id = f"llm-request-{number:03d}"
        record = {"id": request_id, "provider": provider, "model": model, "task": task,
                  "status": "pending", "created_at": datetime.now(timezone.utc).isoformat(),
                  "attempts": 0, "input": payload, "error": None}
        self._write(record)
        return request_id

    def _write(self, record: dict[str, Any]) -> None:
        """Atomically persist a queue record."""
        path = self._path(str(record["id"]))
        temporary = path.with_suffix(".tmp")
        temporary.write_text(yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(path)

    def list(self) -> list[dict[str, Any]]:
        """Return queue records ordered by creation ID."""
        records = []
        if self.root.exists():
            for path in sorted(self.root.glob("llm-request-*.yaml")):
                record = yaml.safe_load(path.read_text(encoding="utf-8"))
                if isinstance(record, dict):
                    records.append(record)
        return records

    def update_status(self, request_id: str, status: str, error: str | None = None) -> None:
        """Update request status and attempt count without losing its payload."""
        if status not in self.STATUSES:
            raise ValueError(f"Unsupported LLM request status: {status}")
        path = self._path(request_id)
        if not path.exists():
            raise KeyError(f"LLM request not found: {request_id}")
        record = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        record["status"] = status
        record["error"] = error
        if status in {"running", "failed", "waiting_for_quota"}:
            record["attempts"] = int(record.get("attempts", 0)) + (1 if status == "running" else 0)
        self._write(record)

    def retry(self, request_id: str) -> None:
        """Return a failed or quota-waiting request to pending."""
        record = next((item for item in self.list() if item.get("id") == request_id), None)
        if record is None:
            raise KeyError(f"LLM request not found: {request_id}")
        if record.get("status") not in {"failed", "waiting_for_quota", "cancelled"}:
            raise ValueError(f"Request cannot be retried from status {record.get('status')}")
        self.update_status(request_id, "pending")

    def cancel(self, request_id: str) -> None:
        """Cancel a request that has not completed."""
        self.update_status(request_id, "cancelled")

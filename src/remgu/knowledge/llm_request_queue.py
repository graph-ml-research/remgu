# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Crash-resilient, file-backed queue for language-model requests."""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import re
import yaml


class LLMRequestQueue:
    """Persist each request before execution and recover interrupted work."""

    STATUSES = {"pending", "running", "completed", "failed", "waiting_for_quota", "cancelled"}

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Initialize the queue below the existing research root.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.root = Path(base_path) / "knowledge" / "llm" / "requests"

    def _path(self, request_id: str) -> Path:
        """Return a safe YAML path for one request identifier.
        
        Args:
            request_id: request id value used by this operation.
        
        Returns:
            Path: A safe YAML path for one request identifier.
        """
        if not re.fullmatch(r"llm-request-[0-9]{3,}", request_id):
            raise ValueError(f"Invalid LLM request ID: {request_id}")
        return self.root / f"{request_id}.yaml"

    def enqueue(self, provider: str, model: str, task: str, payload: dict[str, Any]) -> str:
        """Persist a new pending request and return its stable ID.
        
        Args:
            provider: Provider used for the operation.
            model: model value used by this operation.
            task: task value used by this operation.
            payload: payload value used by this operation.
        
        Returns:
            str: The str produced by this operation: persist a new pending request and return its stable ID.
        """
        self.root.mkdir(parents=True, exist_ok=True)
        existing = [int(match.group(1)) for path in self.root.glob("llm-request-*.yaml")
                    if (match := re.fullmatch(r"llm-request-([0-9]+)\.yaml", path.name))]
        number = max(existing, default=0) + 1
        request_id = f"llm-request-{number:03d}"
        record = {"id": request_id, "provider": provider, "model": model, "task": task,
                  "status": "pending", "created_at": datetime.now(timezone.utc).isoformat(),
                  "updated_at": datetime.now(timezone.utc).isoformat(), "attempts": 0,
                  "input": payload, "error": None, "response_file": None, "provider_used": None,
                  "model_used": None, "usage": None, "cost": None,
                  "cost_currency": None, "cost_unknown": False, "cost_timestamp": None,
                  "attempt_timestamps": []}
        self._write(record)
        return request_id

    def _write(self, record: dict[str, Any]) -> None:
        """Atomically persist a queue record.
        
        Args:
            record: record value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        path = self._path(str(record["id"]))
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(yaml.safe_dump(record, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(path)

    def list(self) -> list[dict[str, Any]]:
        """Return queue records ordered by numeric ID.
        
        Returns:
            list[dict[str, Any]]: Queue records ordered by numeric ID.
        """
        records = []
        if self.root.exists():
            paths = sorted(
                self.root.glob("llm-request-*.yaml"),
                key=lambda path: int(path.stem.rsplit("-", 1)[-1]),
            )
            for path in paths:
                record = yaml.safe_load(path.read_text(encoding="utf-8"))
                if isinstance(record, dict):
                    records.append(record)
        return records

    def get(self, request_id: str) -> dict[str, Any] | None:
        """Load one persisted request.
        
        Args:
            request_id: request id value used by this operation.
        
        Returns:
            dict[str, Any] | None: The dict[str, Any] | None produced by this operation: load one persisted request.
        """
        path = self._path(request_id)
        if not path.exists():
            return None
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None

    def update_status(self, request_id: str, status: str, error: str | None = None,
                      response_file: str | None = None, provider_used: str | None = None,
                      model_used: str | None = None, usage: dict[str, Any] | None = None,
                      cost: float | None = None, cost_currency: str | None = None,
                      cost_unknown: bool | None = None) -> None:
        """Update status, attempts and result metadata without losing the input.
        
        Args:
            request_id: request id value used by this operation.
            status: status value used by this operation.
            error: error value used by this operation. Optional; defaults to the configured value.
            response_file: response file value used by this operation. Optional; defaults to the configured value.
            provider_used: provider used value used by this operation. Optional; defaults to the configured value.
            model_used: model used value used by this operation. Optional; defaults to the configured value.
            usage: usage value used by this operation. Optional; defaults to the configured value.
            cost: cost value used by this operation. Optional; defaults to the configured value.
            cost_currency: cost currency value used by this operation. Optional; defaults to the configured value.
            cost_unknown: cost unknown value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if status not in self.STATUSES:
            raise ValueError(f"Unsupported LLM request status: {status}")
        record = self.get(request_id)
        if record is None:
            raise KeyError(f"LLM request not found: {request_id}")
        if status == "running":
            record["attempts"] = int(record.get("attempts", 0)) + 1
            record.setdefault("attempt_timestamps", []).append(datetime.now(timezone.utc).isoformat())
        record["status"] = status
        record["error"] = error
        if response_file is not None:
            record["response_file"] = response_file
        if provider_used is not None:
            record["provider_used"] = provider_used
        if model_used is not None:
            record["model_used"] = model_used
        if usage is not None:
            record["usage"] = usage
        if cost is not None:
            record["cost"] = cost
            record["cost_timestamp"] = datetime.now(timezone.utc).isoformat()
        if cost_currency is not None:
            record["cost_currency"] = cost_currency
        if cost_unknown is not None:
            record["cost_unknown"] = cost_unknown
            if cost_unknown:
                record["cost_timestamp"] = datetime.now(timezone.utc).isoformat()
        record["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._write(record)

    def retry(self, request_id: str) -> None:
        """Return a failed, quota-waiting or cancelled request to pending.
        
        Args:
            request_id: request id value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        record = self.get(request_id)
        if record is None:
            raise KeyError(f"LLM request not found: {request_id}")
        if record.get("status") not in {"failed", "waiting_for_quota", "cancelled"}:
            raise ValueError(f"Request cannot be retried from status {record.get('status')}")
        self.update_status(request_id, "pending")

    def cancel(self, request_id: str) -> None:
        """Cancel a request that has not completed.
        
        Args:
            request_id: request id value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        record = self.get(request_id)
        if record is None:
            raise KeyError(f"LLM request not found: {request_id}")
        if record.get("status") not in {"pending", "failed", "waiting_for_quota"}:
            raise ValueError(f"Request cannot be cancelled from status {record.get('status')}")
        self.update_status(request_id, "cancelled")

    def recover_interrupted(self) -> list[str]:
        """Move requests left running by a process crash back to pending.
        
        Returns:
            list[str]: The list[str] produced by this operation: move requests left running by a process crash back to pending.
        """
        recovered = []
        for record in self.list():
            if record.get("status") == "running":
                self.update_status(str(record["id"]), "pending", "Recovered after interrupted process")
                recovered.append(str(record["id"]))
        return recovered

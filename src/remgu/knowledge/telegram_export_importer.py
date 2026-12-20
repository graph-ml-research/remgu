# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Proposal-only ingestion of Telegram Desktop JSON exports."""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any
from remgu.knowledge.knowledge_store import KnowledgeStore
from remgu.knowledge.proposal_manager import ProposalManager


class TelegramExportImporter:
    """Convert exported chat messages into private comment proposals for human review."""

    def __init__(self, store: KnowledgeStore) -> None:
        """Bind imported proposals to the local knowledge workspace.
        
        Args:
            store: Persistence store used by the component.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.store = store
        self.proposals = ProposalManager(store)

    def import_json(self, source: str | Path, chat_name: str | None = None) -> list[str]:
        """Create one proposal for a Telegram Desktop JSON export; never write canonical entities.
        
        Args:
            source: source value used by this operation.
            chat_name: chat name value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            list[str]: The list[str] produced by this operation: create one proposal for a Telegram Desktop JSON export; never write canonical entities.
        """
        source_path = Path(source)
        if not source_path.is_file() or source_path.stat().st_size > 100 * 1024 * 1024:
            raise ValueError("Telegram export must be an existing JSON file no larger than 100 MB")
        try:
            data = json.loads(source_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError("Telegram export is not valid UTF-8 JSON") from exc
        messages = data.get("messages", []) if isinstance(data, dict) else []
        if not isinstance(messages, list) or len(messages) > 100_000:
            raise ValueError("Telegram export must contain a messages array with at most 100,000 items")
        proposal_ids = []
        normalized_chat = str(chat_name or data.get("name") or "")
        existing_keys = {
            (str(item.get("source", {}).get("file_name", "")),
             str(item.get("source", {}).get("message_id", "")),
             str(item.get("source", {}).get("chat") or ""),
             str(item.get("source", {}).get("message_index", "")))
            for item in self.store.list("proposal")
            if isinstance(item.get("source"), dict) and item.get("source", {}).get("type") == "telegram_export"
        }
        import hashlib
        for message_index, message in enumerate(messages):
            if not isinstance(message, dict):
                continue
            text = self._message_text(message.get("text", ""))
            if not text.strip():
                continue
            message_id = str(message.get("id", "unknown"))
            message_index_key = str(message_index) if message_id == "unknown" else ""
            source_key = (source_path.name, message_id, normalized_chat, message_index_key)
            if source_key in existing_keys:
                continue
            existing_keys.add(source_key)
            if len(text) > 100_000:
                raise ValueError(f"Telegram message {message_id} exceeds the 100,000-character limit")
            identity = f"{source_path.name}:{normalized_chat}:{message_id}:{message_index}"
            digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:12]
            links = re.findall(r"https?://[^\s<>]+", text)
            entity = {"id": f"telegram-comment-{digest}", "type": "comment",
                      "text": text.strip(), "visibility": "private",
                      "provenance": {"source_type": "telegram_export", "source_id": source_path.name,
                                     "message_id": message_id, "chat": normalized_chat,
                                     "created_by": "importer", "review_status": "unreviewed"},
                      "source": {"type": "telegram", "message_id": message_id,
                                 "date": message.get("date"), "links": links}}
            proposal_id = self.proposals.create({
                "source": {"type": "telegram_export", "file_name": source_path.name,
                           "message_id": message_id, "message_index": message_index_key,
                           "chat": normalized_chat},
                "payload": {"entities": [entity]}, "status": "proposed",
            })
            proposal_ids.append(proposal_id)
        return proposal_ids

    @staticmethod
    def _message_text(value: Any) -> str:
        """Flatten Telegram's text-or-entity-list representation safely.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str: The str produced by this operation: flatten Telegram's text-or-entity-list representation safely.
        """
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return "".join(str(item.get("text", "")) if isinstance(item, dict) else str(item)
                           for item in value)
        return ""

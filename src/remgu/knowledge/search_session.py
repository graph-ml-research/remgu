# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Persistent search decisions with explicit side effects for open/register/link."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse
from datetime import datetime, timezone
from typing import Any, Callable
import webbrowser
import yaml

from remgu.knowledge.research_discovery import ResearchMaterialManager


class SearchSessionManager:
    """Record candidate decisions and execute the requested local action."""

    DECISIONS = {"open", "save", "register", "link", "reject"}

    def __init__(self, base_path: str | Path = ".research") -> None:
        """Init.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.root = self.base_path / "discovery" / "sessions"

    @staticmethod
    def _candidate_key(candidate: dict[str, Any]) -> str:
        """Candidate key.
        
        Args:
            candidate: candidate value used by this operation.
        
        Returns:
            str: The str produced by this operation: candidate key.
        """
        return str(candidate.get("doi") or candidate.get("id") or candidate.get("title"))

    def decide(self, session_id: str, candidate_id: str, decision: str, *,
               note: str | None = None, target_material_id: str | None = None,
               opener: Callable[[str], Any] | None = None) -> dict[str, Any]:
        """Decide.
        
        Args:
            session_id: session id value used by this operation.
            candidate_id: candidate id value used by this operation.
            decision: decision value used by this operation.
            note: note value used by this operation.
            target_material_id: target material id value used by this operation.
            opener: opener value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: decide.
        """
        if decision not in self.DECISIONS:
            raise ValueError(f"Unsupported decision: {decision}")
        if Path(session_id).name != session_id or session_id in {"", ".", ".."}:
            raise ValueError("Invalid search session ID")
        path = self.root / f"{session_id}.yaml"
        if not path.is_file():
            raise KeyError(session_id)
        session = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        candidate = next((item for item in session.get("results", [])
                          if self._candidate_key(item) == candidate_id), None)
        if candidate is None:
            raise KeyError(candidate_id)

        outcome: dict[str, Any] = {"action": decision}
        if decision == "open":
            url = candidate.get("url") or candidate.get("doi_url")
            if not url and candidate.get("doi"):
                url = "https://doi.org/" + str(candidate["doi"])
            if not url:
                raise ValueError("Candidate has no URL or DOI to open")
            if urlparse(str(url)).scheme not in {"http", "https"}:
                raise ValueError("Only HTTP(S) candidate URLs can be opened")
            (opener or webbrowser.open)(str(url))
            outcome["opened_url"] = str(url)
        elif decision == "register":
            material = self._register_candidate(candidate)
            outcome["material_id"] = material["id"]
        elif decision == "link":
            if not target_material_id:
                raise ValueError("link decision requires target_material_id")
            manager = ResearchMaterialManager(self.base_path)
            target = manager.get(target_material_id)
            if target is None:
                raise KeyError(f"Target research material not found: {target_material_id}")
            source = self._register_candidate(candidate)
            links = source.setdefault("links", [])
            relation = {"target_id": target["id"], "target_type": target["type"],
                        "relation": "related_to", "source": "search_session"}
            if relation not in links:
                links.append(relation)
                manager._write(source)
            outcome.update({"material_id": source["id"], "target_material_id": target["id"]})

        outcome.update({"note": note, "decided_at": datetime.now(timezone.utc).isoformat()})
        candidate["user_decision"] = outcome
        temp = path.with_suffix(".tmp")
        temp.write_text(yaml.safe_dump(session, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temp.replace(path)
        return outcome

    def _register_candidate(self, candidate: dict[str, Any]) -> dict[str, Any]:
        """Register candidate.
        
        Args:
            candidate: candidate value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: register candidate.
        """
        manager = ResearchMaterialManager(self.base_path)
        title = str(candidate.get("title") or candidate.get("name") or candidate.get("doi") or candidate.get("id") or "").strip()
        if not title:
            raise ValueError("Candidate has no title or stable identifier to register")
        doi = candidate.get("doi")
        existing = manager.get(str(doi).replace("/", "-") if doi else "") if doi else None
        if existing:
            return existing
        authors = candidate.get("authors") or []
        if authors and isinstance(authors[0], dict):
            authors = [str(author.get("name", "")) for author in authors]
        return manager.register("paper", title, authors=list(authors), year=candidate.get("year"),
                                doi=doi, url=candidate.get("url"), source="search_session",
                                provenance={"search_session_candidate": self._candidate_key(candidate),
                                            "abstract": candidate.get("abstract")})

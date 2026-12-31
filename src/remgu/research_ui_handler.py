# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""HTTP request handling for the local Research UI."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from http.server import SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse


class ResearchUIRequestHandler(SimpleHTTPRequestHandler):
    """Serve Research UI assets and bounded local research API operations."""

    RUNTIME_ID = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:16]

    def __init__(self, *args, ui_server=None, directory=None, **kwargs):
        """Bind the UI service and static directory to one HTTP request handler.

        Args:
            ui_server: ResearchUIServer instance providing workspace operations.
            directory: Generated static UI directory served by the handler.
            *args: Standard HTTP handler positional arguments forwarded to the base class.
            **kwargs: Standard HTTP handler keyword arguments forwarded to the base class.

        Returns:
            None: Initializes the standard request handler and UI reference.
        """
        self.ui_server = ui_server
        super().__init__(*args, directory=directory, **kwargs)

    def do_GET(self) -> None:
        """Return literature ranking JSON or delegate to static file serving.

        Returns:
            None: Writes the HTTP response for the requested resource.
        """
        parsed = urlparse(self.path)
        if parsed.path == "/api/runtime":
            self._send_json(200, {"runtime_id": self.RUNTIME_ID})
            return
        if parsed.path.startswith("/api/entity/"):
            try:
                self._send_json(200, self._entity_card(parsed.path))
            except (KeyError, ValueError) as exc:
                self._send_json(404, {"error": str(exc)})
            return
        if parsed.path == "/api/llm/usage":
            try:
                self._send_json(200, self._usage_summary(parse_qs(parsed.query)))
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            return
        if parsed.path == "/api/records":
            try:
                self._send_json(200, self._records_page(parse_qs(parsed.query)))
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
            return
        if parsed.path == "/api/graph":
            try:
                self._send_json(200, self._graph_data(parse_qs(parsed.query)))
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
            return
        if parsed.path == "/api/literature":
            query = parse_qs(parsed.query)
            material_id = (query.get("material_id") or [""])[0]
            try:
                from remgu.knowledge.literature_ranker import LocalLiteratureRanker
                material_type = (query.get("material_type") or [""])[0] or None
                year_from = int((query.get("year_from") or [""])[0]) if (query.get("year_from") or [""])[0] else None
                year_to = int((query.get("year_to") or [""])[0]) if (query.get("year_to") or [""])[0] else None
                result = LocalLiteratureRanker(self.ui_server.store).rank(
                    material_id, 30, material_type, year_from, year_to)
                self._send_json(200, {"results": result})
            except (KeyError, ValueError) as exc:
                self._send_json(400, {"error": str(exc)})
            return
        super().do_GET()

    def do_POST(self) -> None:
        """Persist explicit candidate review decisions from the local UI.

        Returns:
            None: Writes a JSON success or error response.
        """
        endpoint = urlparse(self.path).path
        if endpoint not in {"/api/match/decision", "/api/proposal/review", "/api/hypothesis",
                            "/api/hypothesis/link", "/api/simulation/run", "/api/paper-synthesis"}:
            self._send_json(404, {"error": "Unknown API endpoint"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 65536:
                raise ValueError("Request body must be between 1 and 65536 bytes")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if endpoint == "/api/paper-synthesis":
                from remgu.knowledge.paper_synthesis_service import PaperSynthesisService
                service = PaperSynthesisService(self.ui_server.store)
                result = service.generate(
                    str(payload.get("paper_id", "")),
                    provider_name=payload.get("provider"),
                    allow_private_external=bool(payload.get("allow_private_external", False)),
                    force=bool(payload.get("force", False)),
                )
                self._send_json(200, {"synthesis": result})
                return
            if endpoint == "/api/simulation/run":
                from dataclasses import asdict
                from remgu.simulation.simulation_config import SimulationConfig
                from remgu.simulation.simulation_runner import SimulationRunner
                config = SimulationConfig(
                    experiment_id=str(payload.get("experiment_id") or "research-ui-run"),
                    hypothesis=str(payload.get("hypothesis") or "Exploratory graph simulation"),
                    seed=int(payload.get("seed", 0)),
                    community_sizes=(int(payload.get("nodes_a", 5)), int(payload.get("nodes_b", 5))),
                    edge_probability=float(payload.get("edge_probability", 0.6)),
                    critical_bridge=bool(payload.get("critical_bridge", True)),
                )
                result = SimulationRunner().run(config)
                output_dir = self.ui_server.base_path / "simulations"
                output_dir.mkdir(parents=True, exist_ok=True)
                output_path = output_dir / (config.experiment_id.replace("/", "-") + ".json")
                output_path.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
                self._send_json(200, {"result": asdict(result), "path": str(output_path.relative_to(self.ui_server.base_path))})
                return
            if endpoint == "/api/hypothesis/link":
                from remgu.knowledge.hypothesis_manager import HypothesisManager
                HypothesisManager(self.ui_server.store).link_entity(
                    str(payload["hypothesis_id"]), str(payload["entity_type"]),
                    str(payload["entity_id"]))
                self._send_json(200, {"linked": True})
                return
            if endpoint == "/api/hypothesis":
                from remgu.knowledge.hypothesis_manager import HypothesisManager
                note_id = HypothesisManager(self.ui_server.store).create(
                    str(payload.get("text", "")),
                    hypothesis_type=str(payload.get("note_type", "hypothesis")),
                    author="researcher_ui",
                    linked_materials=list(payload.get("linked_materials", [])),
                    linked_concepts=list(payload.get("linked_concepts", [])),
                    linked_relations=list(payload.get("linked_relations", [])),
                    linked_claims=list(payload.get("linked_claims", [])),
                    linked_results=list(payload.get("linked_results", [])),
                )
                self._send_json(201, {"id": note_id})
                return
            if endpoint == "/api/proposal/review":
                from remgu.knowledge.proposal_manager import ProposalManager
                accepted = ProposalManager(self.ui_server.store).review(
                    str(payload["proposal_id"]), str(payload["decision"]),
                    selected_items=[str(payload["item_id"])], reviewer="researcher_ui",
                )
                self._send_json(200, {"reviewed_items": accepted})
                return
            from remgu.knowledge.research_matcher import ResearchMatcher
            matcher = ResearchMatcher(self.ui_server.store)
            if payload.get("decision") == "create_relation":
                relation_id = matcher.create_accepted_relation(
                    str(payload["proposal_id"]), str(payload["concept_id"]),
                    str(payload["candidate_id"]),
                )
                self._send_json(200, {"relation_id": relation_id})
                return
            result = matcher.record_decision(
                str(payload["proposal_id"]), str(payload["concept_id"]),
                str(payload["candidate_id"]), str(payload["decision"]),
                payload.get("relation_type"), str(payload.get("explanation", "")),
            )
            self._send_json(200, {"candidate": result})
        except (KeyError, ValueError, TypeError, PermissionError, RuntimeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})

    def do_PATCH(self) -> None:
        """Update a research note's text or lifecycle status.

        Returns:
            None: Writes the updated note or a JSON error response.
        """
        from urllib.parse import unquote
        note_id = unquote(urlparse(self.path).path.removeprefix("/api/hypothesis/"))
        if not note_id or "/" in note_id:
            self._send_json(404, {"error": "Unknown hypothesis endpoint"})
            return
        try:
            payload = self._read_json_body()
            from remgu.knowledge.hypothesis_manager import HypothesisManager
            manager = HypothesisManager(self.ui_server.store)
            if "text" in payload:
                manager.update_text(note_id, str(payload["text"]), "researcher_ui")
            if "status" in payload:
                manager.set_status(note_id, str(payload["status"]), payload.get("interpretation"))
            self._send_json(200, {"note": self.ui_server.store.get("hypothesis", note_id)})
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})

    def do_DELETE(self) -> None:
        """Delete a research note after an explicit UI action.

        Returns:
            None: Writes whether the requested note was deleted.
        """
        from urllib.parse import unquote
        note_id = unquote(urlparse(self.path).path.removeprefix("/api/hypothesis/"))
        if not note_id or "/" in note_id:
            self._send_json(404, {"error": "Unknown hypothesis endpoint"})
            return
        deleted = self.ui_server.store.delete("hypothesis", note_id)
        self._send_json(200 if deleted else 404, {"deleted": deleted, "id": note_id})

    def _read_json_body(self) -> dict:
        """Read and validate a bounded JSON object from the active request.

        Returns:
            dict: Parsed JSON object supplied by the UI client.
        """
        length = int(self.headers.get("Content-Length", "0"))
        if length < 1 or length > 65536:
            raise ValueError("Request body must be between 1 and 65536 bytes")
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object")
        return payload


    def _entity_card(self, path: str) -> dict:
        """Load one research entity and all directly linked workspace records.

        Args:
            path: URL path containing the entity type and stable identifier.

        Returns:
            dict: The entity payload and typed links to its sources and dependants.
        """
        from urllib.parse import unquote
        parts = [unquote(part) for part in path.split("/") if part]
        if len(parts) != 4 or parts[:2] != ["api", "entity"]:
            raise ValueError("Expected /api/entity/<type>/<id>")
        entity_type, entity_id = parts[2], parts[3]
        if entity_type not in self.ui_server.store.TYPES:
            raise ValueError(f"Unsupported entity type: {entity_type}")
        entity = self.ui_server.store.get(entity_type, entity_id)
        discovery_records = []
        if entity is None and entity_type == "paper":
            from remgu.knowledge.research_material_manager import ResearchMaterialManager
            manager = ResearchMaterialManager(self.ui_server.base_path)
            entity = manager.get(entity_id)
            discovery_records = manager.list()
        if entity is None:
            raise KeyError(f"Entity not found: {entity_type}/{entity_id}")
        records = self.ui_server.store.list() + discovery_records
        linked_fields = {"linked_materials", "linked_concepts", "linked_relations",
                         "linked_claims", "linked_results", "linked_entities",
                         "materials", "concepts", "concept_ids", "related_concepts",
                         "claims", "claim_ids", "results", "result_ids", "relations",
                         "relation_ids", "linked_papers", "paper_ids", "material_ids",
                         "paper_id", "material_id", "concept_id", "claim_id", "result_id",
                         "relation_id", "source", "target", "entity_id", "parent_id",
                         "source_id", "source_material_id", "source_paper_id", "linked_sources"}
        links = {}
        for record in records:
            record_id = str(record.get("id", ""))
            record_type = str(record.get("type", ""))
            if record_id == entity_id and record_type == entity_type:
                continue
            matched_fields = []
            stack = [(key, value) for key, value in record.items()]
            while stack:
                key, value = stack.pop()
                if isinstance(value, dict):
                    stack.extend(value.items())
                elif isinstance(value, list):
                    stack.extend((key, item) for item in value)
                elif key in linked_fields and str(value) == entity_id:
                    matched_fields.append(key)
            if matched_fields:
                link_key = (record_type, record_id)
                links[link_key] = {"type": record_type, "id": record_id,
                                   "title": record.get("title") or record.get("name") or record.get("text") or record_id,
                                   "relationship": ", ".join(sorted(set(matched_fields)))}
        research_review = None
        if entity_type == "paper":
            proposals = []
            for proposal in self.ui_server.store.list("proposal"):
                source = proposal.get("source") or {}
                proposal_material = (source.get("paper_id") or source.get("material_id")
                                     or proposal.get("paper_id") or proposal.get("material_id"))
                if str(proposal_material or "") == entity_id:
                    proposals.append(proposal)
                    link_key = ("proposal", str(proposal.get("id")))
                    links[link_key] = {"type": "proposal", "id": str(proposal.get("id")),
                                       "title": proposal.get("title") or proposal.get("id"),
                                       "relationship": "analysis proposal"}
            proposals.sort(key=lambda item: str(item.get("created_at", "")))
            latest = proposals[-1] if proposals else {}
            payload = latest.get("payload") or {}
            if not isinstance(payload, dict):
                payload = {}
            entities = payload.get("entities") or []
            if not isinstance(entities, list):
                entities = []
            linked_entities = [item for item in records if isinstance(item, dict)
                               and item.get("type") != "proposal"
                               and ResearchUIRequestHandler._record_belongs_to_material(item, entity_id)]
            from remgu.knowledge.paper_synthesis_service import PaperSynthesisService
            synthesis = PaperSynthesisService(self.ui_server.store).get(entity_id)
            research_review = {
                "synthesis": synthesis,
                "proposal_id": latest.get("id"),
                "proposal_status": latest.get("status"),
                "metadata": payload.get("metadata") or {},
                "short_explanation": payload.get("short_explanation"),
                "summary": payload.get("summary") or {},
                "experiments": payload.get("experiments") or [],
                "critical_review": payload.get("critical_review") or {},
                "key_formulas": payload.get("key_formulas") or [],
                "analysis_status": payload.get("analysis_status") or {},
                "entities": entities,
                "linked_entities": linked_entities,
                "proposals_count": len(proposals),
            }
        response = {"entity": entity, "entity_type": entity_type, "entity_id": entity_id,
                    "links": sorted(links.values(), key=lambda item: (item["type"], item["title"]))}
        if research_review is not None:
            response["research_review"] = research_review
        return response

    @staticmethod
    def _record_belongs_to_material(record: dict, material_id: str) -> bool:
        """Check whether a knowledge record explicitly cites the selected paper.

        Args:
            record: Knowledge record to inspect.
            material_id: Stable identifier of the selected paper.

        Returns:
            bool: True when a direct source or provenance link matches the paper.
        """
        provenance = record.get("provenance") or {}
        source = record.get("source") or {}
        if not isinstance(provenance, dict):
            provenance = {}
        if not isinstance(source, dict):
            source = {}
        values = [record.get("paper_id"), record.get("material_id"),
                  record.get("source_id"), provenance.get("source_id"),
                  provenance.get("material_id"), source.get("paper_id"),
                  source.get("material_id")]
        for field in ("paper_ids", "source_ids", "linked_materials", "related_papers"):
            value = record.get(field) or []
            values.extend(value if isinstance(value, list) else [value])
        return material_id in {str(value) for value in values if value is not None}

    def _graph_data(self, query: dict) -> dict:
        """Return a filtered, bounded ontology subgraph with evidence metadata.

        Args:
            query: Optional concept, depth, node, relation and provenance filters.

        Returns:
            dict: Filtered nodes and directed edges with pagination-safe metadata.
        """
        concept_id = (query.get("concept_id") or [""])[0]
        search = (query.get("q") or [""])[0].casefold()
        node_type = (query.get("node_type") or [""])[0].casefold()
        relation_type = (query.get("relation_type") or [""])[0].casefold()
        provenance_filter = (query.get("provenance") or [""])[0].casefold()
        status_filter = (query.get("status") or [""])[0].casefold()
        try:
            limit = min(100, max(1, int((query.get("limit") or ["30"])[0])))
            depth = min(3, max(1, int((query.get("depth") or ["1"])[0])))
        except ValueError:
            raise ValueError("Graph limit and depth must be integers")
        concepts = self.ui_server.store.list("concept")
        by_id = {str(item.get("id")): item for item in concepts if item.get("id")}
        relations = self.ui_server.store.list("relation")
        if concept_id and concept_id not in by_id:
            raise KeyError(f"Concept not found: {concept_id}")

        allowed_relations = []
        for relation in relations:
            predicate = str(relation.get("predicate") or relation.get("relation_type") or "related")
            if relation_type and predicate.casefold() != relation_type:
                continue
            relation_status = str(relation.get("status", "")).casefold()
            relation_provenance = json.dumps(
                relation.get("provenance") or {}, ensure_ascii=False, default=str).casefold()
            if status_filter and status_filter not in relation_status:
                continue
            if provenance_filter and provenance_filter not in relation_provenance:
                continue
            allowed_relations.append(relation)

        selected = {concept_id} if concept_id else set(by_id)
        if concept_id:
            frontier = {concept_id}
            for _ in range(depth):
                neighbors = set()
                for relation in allowed_relations:
                    source = str(relation.get("source", ""))
                    target = str(relation.get("target", ""))
                    if source in frontier and target in by_id:
                        neighbors.add(target)
                    if target in frontier and source in by_id:
                        neighbors.add(source)
                neighbors -= selected
                selected.update(neighbors)
                frontier = neighbors
                if not frontier:
                    break

        ordered_ids = sorted(
            item_id for item_id in selected
            if item_id in by_id and ResearchUIRequestHandler._matches_graph_node(
                item_id, by_id[item_id], search, node_type, status_filter, provenance_filter
            )
        )[:limit]
        node_ids = set(ordered_ids)
        nodes = []
        groups = {}
        for item_id in ordered_ids:
            item = by_id[item_id]
            item_type = str(item.get("type", "concept"))
            item_status = str(item.get("status") or "unspecified")
            group_id = f"{item_type}:{item_status}"
            groups.setdefault(group_id, {"id": group_id, "type": item_type,
                                         "status": item_status, "node_ids": []})
            groups[group_id]["node_ids"].append(item_id)
            nodes.append({"id": item_id, "name": item.get("name", item_id),
                          "type": item_type, "group_id": group_id,
                          "definition": item.get("definition"), "status": item.get("status"),
                          "provenance": item.get("provenance")})
        edges = []
        for relation in allowed_relations:
            source, target = str(relation.get("source", "")), str(relation.get("target", ""))
            if source in node_ids and target in node_ids:
                edges.append({"id": relation.get("id"), "source": source, "target": target,
                              "type": relation.get("predicate") or relation.get("relation_type"),
                              "status": relation.get("status"),
                              "source_group": next((node["group_id"] for node in nodes if node["id"] == source), None),
                              "target_group": next((node["group_id"] for node in nodes if node["id"] == target), None),
                              "evidence": relation.get("evidence"),
                              "provenance": relation.get("provenance")})
        return {"nodes": nodes, "edges": edges, "groups": list(groups.values()),
                "limit": limit, "depth": depth, "expanded_from": concept_id or None,
                "filters": {"q": search, "node_type": node_type,
                            "relation_type": relation_type, "status": status_filter,
                            "provenance": provenance_filter}}

    @staticmethod
    def _matches_graph_node(item_id: str, item: dict, search: str,
                            node_type: str, status_filter: str,
                            provenance_filter: str) -> bool:
        """Apply text, type, status and provenance filters to one graph node.

        Args:
            item_id: Stable identifier of the graph node.
            item: Stored node record.
            search: Case-folded text query.
            node_type: Optional required node type.
            status_filter: Optional status substring.
            provenance_filter: Optional provenance substring.

        Returns:
            bool: True when the node satisfies every active filter.
        """
        provenance = item.get("provenance") or {}
        if node_type and str(item.get("type", "concept")).casefold() != node_type:
            return False
        if status_filter and status_filter not in str(item.get("status", "")).casefold():
            return False
        if provenance_filter and provenance_filter not in json.dumps(
                provenance, ensure_ascii=False, default=str).casefold():
            return False
        searchable = (item_id + " " + str(item.get("name", "")) + " "
                      + str(item.get("definition", ""))).casefold()
        return not search or search in searchable

    def _records_page(self, query: dict) -> dict:
        """Return filtered and sorted workspace records with bounded pagination.

        Args:
            query: Parsed URL query parameters for type, status, search and page.

        Returns:
            dict: Page records, total matches, offset and effective limit.
        """
        from remgu.knowledge.research_material_manager import ResearchMaterialManager
        record_type = (query.get("type") or [""])[0]
        status = (query.get("status") or [""])[0].casefold()
        search = (query.get("q") or [""])[0].casefold()
        sort_key = (query.get("sort") or ["title"])[0]
        try:
            offset = max(0, int((query.get("offset") or ["0"])[0]))
            limit = min(100, max(1, int((query.get("limit") or ["25"])[0])))
        except ValueError:
            raise ValueError("offset and limit must be integers")
        records = []
        categories = {"material": "paper", "proposal": "proposal", "concept": "concept",
                      "relation": "relation", "hypothesis": "hypothesis"}
        selected = [record_type] if record_type else list(categories)
        for category in selected:
            entity_type = categories.get(category)
            if entity_type is None:
                raise ValueError(f"Unsupported record type: {category}")
            records.extend(dict(item, _ui_type=category) for item in self.ui_server.store.list(entity_type))
        if not record_type or record_type == "material":
            known = {str(item.get("id")) for item in records}
            for item in ResearchMaterialManager(self.ui_server.base_path).list():
                if str(item.get("id")) not in known:
                    records.append(dict(item, _ui_type="material"))
        if status:
            records = [item for item in records if status in str(item.get("status", "")).casefold()]
        if search:
            records = [item for item in records if search in json.dumps(item, ensure_ascii=False, default=str).casefold()]
        records.sort(key=lambda item: str(item.get(sort_key) or item.get("title") or item.get("id", "")).casefold())
        total = len(records)
        return {"records": records[offset:offset + limit], "total": total,
                "offset": offset, "limit": limit}

    def _usage_summary(self, query: dict | None = None) -> dict:
        """Aggregate completed LLM usage for an optional ISO date range.

        Args:
            query: Optional parsed query containing inclusive since and until dates.

        Returns:
            dict: Token totals, known currency totals and unknown-cost request count.
        """
        from datetime import date
        from remgu.knowledge.llm_request_queue import LLMRequestQueue
        query = query or {}
        try:
            since = date.fromisoformat((query.get("since") or [""])[0]) if (query.get("since") or [""])[0] else None
            until = date.fromisoformat((query.get("until") or [""])[0]) if (query.get("until") or [""])[0] else None
        except ValueError as exc:
            raise ValueError("Usage dates must use YYYY-MM-DD format") from exc
        if since and until and since > until:
            raise ValueError("Usage start date must not be after end date")
        totals = {"input_tokens": 0, "output_tokens": 0, "requests": 0}
        costs = {}
        unknown = 0
        for record in LLMRequestQueue(self.ui_server.base_path).list():
            if record.get("status") != "completed":
                continue
            created = str(record.get("created_at") or "")[:10]
            if since and created < since.isoformat():
                continue
            if until and created > until.isoformat():
                continue
            totals["requests"] += 1
            usage = record.get("usage") or {}
            totals["input_tokens"] += int(usage.get("prompt_tokens", 0) or 0)
            totals["output_tokens"] += int(usage.get("completion_tokens", 0) or 0)
            if record.get("cost_unknown") or record.get("cost") is None:
                unknown += 1
            else:
                currency = str(record.get("cost_currency") or "unknown")
                costs[currency] = costs.get(currency, 0.0) + float(record["cost"])
        return {"totals": totals, "known_cost": costs, "unknown_cost_requests": unknown,
                "period": {"since": since.isoformat() if since else None,
                           "until": until.isoformat() if until else None}}

    def _send_json(self, status: int, payload: dict) -> None:
        """Write a UTF-8 JSON response with explicit content and cache headers.

        Args:
            status: HTTP status code to send.
            payload: JSON-compatible response mapping.

        Returns:
            None: Writes the response to the active HTTP connection.
        """
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

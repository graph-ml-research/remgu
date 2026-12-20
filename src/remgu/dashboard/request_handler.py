from __future__ import annotations
from http.server import BaseHTTPRequestHandler
from typing import Any
import json
from urllib.parse import urlparse


class RequestHandler(BaseHTTPRequestHandler):
            """Handle a deliberately small set of safe dashboard endpoints."""

            def log_message(self, format: str, *args: Any) -> None:
                """Log message.
                
                Args:
                    format: format value used by this operation.
                    *args: *args value used by this operation.
                
                Returns:
                    None: No value is returned; the method performs the operation described above.
                """
                return

            def _send(self, status: int, content_type: str, body: bytes) -> None:
                """Send.
                
                Args:
                    status: status value used by this operation.
                    content_type: content type value used by this operation.
                    body: body value used by this operation.
                
                Returns:
                    None: No value is returned; the method performs the operation described above.
                """
                self.send_response(status); self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body))); self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'")
                self.end_headers(); self.wfile.write(body)

            def do_GET(self) -> None:
                """Do GET.
                
                Returns:
                    None: No value is returned; the method performs the operation described above.
                """
                path = urlparse(self.path).path
                if path == "/":
                    self._send(200, "text/html; charset=utf-8", self.server.owner._page().encode("utf-8")); return
                if path == "/api/state":
                    self._send(200, "application/json; charset=utf-8", json.dumps(self.server.owner.snapshot(), ensure_ascii=False).encode()); return
                if path == "/events":
                    self.send_response(200); self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache"); self.send_header("X-Content-Type-Options", "nosniff"); self.end_headers()
                    try:
                        self.wfile.write(b": connected\n\n"); self.wfile.flush()
                        previous = -1
                        for _ in range(600):
                            with self.server.owner._condition:
                                self.server.owner._condition.wait(timeout=1.0)
                                snapshot = self.server.owner.snapshot()
                            with self.server.owner._condition:
                                current = (self.server.owner._state_revision, self.server.owner._event_revision)
                            if current != previous:
                                payload = json.dumps(snapshot, ensure_ascii=False, default=str).replace("\n", "\\n")
                                self.wfile.write(f"data: {payload}\n\n".encode("utf-8")); self.wfile.flush(); previous = current
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        return
                    return
                self._send(404, "text/plain; charset=utf-8", b"Not found")

            def do_POST(self) -> None:
                """Do POST.
                
                Returns:
                    None: No value is returned; the method performs the operation described above.
                """
                if urlparse(self.path).path != "/api/command":
                    self._send(404, "application/json", b'{"error":"not found"}'); return
                if self.server.owner.controller is None:
                    self._send(403, "application/json", b'{"error":"controls unavailable"}'); return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length < 1 or length > 8192: raise ValueError("invalid request size")
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(payload, dict): raise ValueError("request must be an object")
                    if payload.get("action") == "parameter":
                        result = self.server.owner.controller.apply_parameter(payload.get("name"), payload.get("value"))
                    else:
                        result = self.server.owner.controller.execute(payload.get("action", ""))
                    self.server.owner.publish_event({"type": "control", "message": "Control action recorded", "details": result})
                    body = json.dumps({"ok": True, "result": result}, ensure_ascii=False, default=str).encode()
                    self._send(200, "application/json; charset=utf-8", body)
                except (ValueError, TypeError, RuntimeError, json.JSONDecodeError) as exc:
                    body = json.dumps({"ok": False, "error": str(exc)}).encode()
                    self._send(400, "application/json; charset=utf-8", body)

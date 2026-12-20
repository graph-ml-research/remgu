# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""GigaChat REST adapter with OAuth token renewal and verified TLS by default."""
from __future__ import annotations
import json
import ssl
import uuid
from datetime import datetime, timezone, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from typing import Any
from remgu.knowledge.llm_provider import LLMProvider


class GigaChatProvider(LLMProvider):
    """Call GigaChat REST API using an Authorization Key and short-lived OAuth tokens."""

    DEFAULT_BASE_URL = "https://api.giga.chat/v1"
    DEFAULT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

    def __init__(self, model: str, credentials: str, base_url: str | None = None,
                 oauth_url: str | None = None, scope: str = "GIGACHAT_API_PERS",
                 timeout: int = 60, ca_bundle: str | None = None) -> None:
        """Configure GigaChat credentials, scope, endpoints and optional trusted CA bundle.
        
        Args:
            model: model value used by this operation.
            credentials: credentials value used by this operation.
            base_url: base url value used by this operation. Optional; defaults to the configured value.
            oauth_url: oauth url value used by this operation. Optional; defaults to the configured value.
            scope: scope value used by this operation. Optional; defaults to the configured value.
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
            ca_bundle: ca bundle value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if scope not in {"GIGACHAT_API_PERS", "GIGACHAT_API_B2B", "GIGACHAT_API_CORP"}:
            raise ValueError(f"Unsupported GigaChat scope: {scope}")
        self.model = model
        self.credentials = credentials
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")
        self.oauth_url = oauth_url or self.DEFAULT_OAUTH_URL
        self.scope = scope
        self.timeout = timeout
        self.ssl_context = ssl.create_default_context(cafile=ca_bundle) if ca_bundle else ssl.create_default_context()
        self._access_token: str | None = None
        self._expires_at: datetime | None = None

    def _token(self) -> str:
        """Return a cached access token or request a new OAuth token.
        
        Returns:
            str: A cached access token or request a new OAuth token.
        """
        now = datetime.now(timezone.utc)
        if self._access_token and self._expires_at and now < self._expires_at - timedelta(seconds=60):
            return self._access_token
        payload = urlencode({"scope": self.scope}).encode("ascii")
        request = Request(self.oauth_url, data=payload, headers={
            "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json",
            "RqUID": str(uuid.uuid4()), "Authorization": f"Basic {self.credentials}",
        }, method="POST")
        try:
            with urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("GigaChat OAuth rate limit or quota reached (HTTP 429)") from exc
            raise RuntimeError(f"GigaChat OAuth returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("GigaChat OAuth connection failed or timed out") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("GigaChat OAuth returned invalid JSON") from exc
        token = data.get("access_token")
        if not token:
            raise RuntimeError("GigaChat OAuth response has no access_token")
        self._access_token = str(token)
        expires_at = data.get("expires_at")
        if expires_at:
            expires_value = float(expires_at)
            if expires_value > 10**12:
                expires_value /= 1000
            self._expires_at = datetime.fromtimestamp(expires_value, tz=timezone.utc)
        else:
            self._expires_at = now + timedelta(minutes=29)
        return self._access_token

    def generate(self, prompt: str, temperature: float = 0.0, max_tokens: int = 4000) -> str:
        """Send a non-streaming chat completion and return assistant text.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: send a non-streaming chat completion and return assistant text.
        """
        return self._generate(prompt, temperature, max_tokens, structured=False)

    def generate_structured(self, prompt: str, temperature: float = 0.0,
                            max_tokens: int = 4000) -> str:
        """Use prompt-constrained JSON; the documented GigaChat chat API has no JSON-mode field.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: use prompt-constrained JSON; the documented GigaChat chat API has no JSON-mode field.
        """
        return self._generate(prompt, temperature, max_tokens, structured=False)

    def _generate(self, prompt: str, temperature: float, max_tokens: int, structured: bool) -> str:
        """Send a chat-completion request with optional structured-output mode.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation.
            max_tokens: max tokens value used by this operation.
            structured: structured value used by this operation.
        
        Returns:
            str: The str produced by this operation: send a chat-completion request with optional structured-output mode.
        """
        token = self._token()
        payload: dict[str, Any] = {
            "model": self.model, "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature, "max_tokens": max_tokens, "stream": False,
        }
        if structured:
            payload["response_format"] = {"type": "json_object"}
        payload = json.dumps(payload).encode("utf-8")
        request = Request(self.base_url + "/chat/completions", data=payload, headers={
            "Content-Type": "application/json", "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        }, method="POST")
        try:
            with urlopen(request, timeout=self.timeout, context=self.ssl_context) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read(2000).decode("utf-8", errors="replace").casefold()
            if structured and exc.code in {400, 422} and any(
                marker in body for marker in ("response_format", "json_object", "not supported")
            ):
                raise RuntimeError("JSON mode unsupported by this endpoint") from exc
            if exc.code == 429:
                raise RuntimeError("GigaChat rate limit or quota reached (HTTP 429)") from exc
            if exc.code == 401:
                self._access_token = None
                self._expires_at = None
                raise RuntimeError("GigaChat access token was rejected; retry the request") from exc
            raise RuntimeError(f"GigaChat returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("GigaChat connection failed or timed out") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("GigaChat returned invalid JSON") from exc
        usage = data.get("usage")
        self.last_usage = usage if isinstance(usage, dict) else None
        try:
            content = data["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("message content is not text")
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("GigaChat returned an unsupported response format") from exc

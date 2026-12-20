# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""OpenAI-compatible chat-completions adapter using only the standard library."""
from __future__ import annotations
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from typing import Any
from remgu.knowledge.llm_provider import LLMProvider


class OpenAICompatibleProvider(LLMProvider):
    """Call an explicitly configured OpenAI-compatible chat-completions endpoint."""

    def __init__(self, base_url: str, model: str, api_key: str | None = None,
                 timeout: int = 60, extra_headers: dict[str, str] | None = None) -> None:
        """Configure endpoint, model, optional bearer token and request timeout.
        
        Args:
            base_url: base url value used by this operation.
            model: model value used by this operation.
            api_key: api key value used by this operation. Optional; defaults to the configured value.
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
            extra_headers: extra headers value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.extra_headers = dict(extra_headers or {})

    def generate(self, prompt: str, temperature: float = 0.0, max_tokens: int = 4000) -> str:
        """Send a standard chat-completions request.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: send a standard chat-completions request.
        """
        return self._generate(prompt, temperature, max_tokens, structured=False)

    def generate_structured(self, prompt: str, temperature: float = 0.0,
                            max_tokens: int = 4000) -> str:
        """Request JSON-object output, falling back only when the endpoint rejects JSON mode.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: request JSON-object output, falling back only when the endpoint rejects JSON mode.
        """
        try:
            return self._generate(prompt, temperature, max_tokens, structured=True)
        except RuntimeError as exc:
            message = str(exc).casefold()
            if "json mode unsupported" in message:
                return self._generate(prompt, temperature, max_tokens, structured=False)
            raise

    def _generate(self, prompt: str, temperature: float, max_tokens: int, structured: bool) -> str:
        """Send one request and parse the common chat-completions response.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation.
            max_tokens: max tokens value used by this operation.
            structured: structured value used by this operation.
        
        Returns:
            str: The str produced by this operation: send one request and parse the common chat-completions response.
        """
        payload: dict[str, Any] = {
            "model": self.model, "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature, "max_tokens": max_tokens,
        }
        if structured:
            payload["response_format"] = {"type": "json_object"}
        request = Request(self.base_url + "/chat/completions",
                          data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json", **self.extra_headers,
                                   **({"Authorization": f"Bearer {self.api_key}"} if self.api_key else {})},
                          method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read(2000).decode("utf-8", errors="replace").casefold()
            if structured and exc.code in {400, 422} and any(
                marker in body for marker in ("response_format", "json_object", "structured output", "not supported")
            ):
                raise RuntimeError("JSON mode unsupported by this endpoint") from exc
            if exc.code == 429:
                raise RuntimeError("LLM provider rate limit or quota reached (HTTP 429)") from exc
            raise RuntimeError(f"LLM provider returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("LLM provider connection failed or timed out") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("LLM provider returned invalid JSON") from exc
        usage = data.get("usage")
        self.last_usage = usage if isinstance(usage, dict) else None
        try:
            content = data["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
            if not isinstance(content, str):
                raise TypeError("message content is not text")
            return content
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("LLM provider returned an unsupported response format") from exc

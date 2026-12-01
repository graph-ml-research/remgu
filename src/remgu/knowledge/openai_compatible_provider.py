# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Minimal OpenAI-compatible chat-completions adapter using the standard library."""
from __future__ import annotations
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from typing import Any


class OpenAICompatibleProvider:
    """Call an explicitly configured OpenAI-compatible endpoint."""

    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: int = 60) -> None:
        """Configure endpoint, model, optional bearer token and request timeout."""
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def generate(self, prompt: str, temperature: float = 0.0, max_tokens: int = 4000) -> str:
        """Send a chat-completions request and return assistant text."""
        payload = json.dumps({"model": self.model, "messages": [{"role": "user", "content": prompt}],
                              "temperature": temperature, "max_tokens": max_tokens}).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(self.base_url + "/chat/completions", data=payload, headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 429:
                raise RuntimeError("LLM provider rate limit or quota reached (HTTP 429)") from exc
            raise RuntimeError(f"LLM provider returned HTTP {exc.code}") from exc
        except URLError as exc:
            raise RuntimeError("LLM provider connection failed") from exc
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("LLM provider returned an unsupported response format") from exc

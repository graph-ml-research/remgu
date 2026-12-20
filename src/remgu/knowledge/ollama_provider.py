# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Ollama local chat API adapter."""
from __future__ import annotations
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from remgu.knowledge.llm_provider import LLMProvider


class OllamaProvider(LLMProvider):
    """Generate text using a locally hosted Ollama model."""

    def __init__(self, base_url: str, model: str, timeout: int = 120) -> None:
        """Configure the local Ollama server and model.
        
        Args:
            base_url: base url value used by this operation.
            model: model value used by this operation.
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def generate(self, prompt: str, temperature: float = 0.0, max_tokens: int = 4000) -> str:
        """Call Ollama's non-streaming /api/chat endpoint.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: call Ollama's non-streaming /api/chat endpoint.
        """
        return self._generate(prompt, temperature, max_tokens, structured=False)

    def generate_structured(self, prompt: str, temperature: float = 0.0,
                            max_tokens: int = 4000) -> str:
        """Ask Ollama to constrain the response to JSON, falling back on older servers.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: ask Ollama to constrain the response to JSON, falling back on older servers.
        """
        try:
            return self._generate(prompt, temperature, max_tokens, structured=True)
        except RuntimeError as exc:
            if "JSON mode unsupported" in str(exc):
                return self._generate(prompt, temperature, max_tokens, structured=False)
            raise

    def _generate(self, prompt: str, temperature: float, max_tokens: int, structured: bool) -> str:
        """Send one request using Ollama's native JSON format option when requested.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation.
            max_tokens: max tokens value used by this operation.
            structured: structured value used by this operation.
        
        Returns:
            str: The str produced by this operation: send one request using Ollama's native JSON format option when requested.
        """
        payload = {"model": self.model, "stream": False,
                   "messages": [{"role": "user", "content": prompt}],
                   "options": {"temperature": temperature, "num_predict": max_tokens}}
        if structured:
            payload["format"] = "json"
        request = Request(self.base_url + "/api/chat", data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            body = exc.read(2000).decode("utf-8", errors="replace").casefold()
            if structured and exc.code in {400, 422} and any(
                marker in body for marker in ("format", "json", "unsupported")
            ):
                raise RuntimeError("JSON mode unsupported by this Ollama server") from exc
            raise RuntimeError(f"Ollama returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError) as exc:
            raise RuntimeError("Ollama server is unavailable or timed out") from exc
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise RuntimeError("Ollama returned invalid JSON") from exc
        self.last_usage = {
            "prompt_tokens": data.get("prompt_eval_count"),
            "completion_tokens": data.get("eval_count"),
        }
        try:
            return str(data["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise RuntimeError("Ollama returned an unsupported response format") from exc

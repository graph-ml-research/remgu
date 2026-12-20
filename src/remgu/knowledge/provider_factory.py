# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Construct configured LLM provider adapters without optional dependencies."""
from __future__ import annotations
from typing import Any
from remgu.knowledge.openai_compatible_provider import OpenAICompatibleProvider
from remgu.knowledge.deepseek_provider import DeepSeekProvider
from remgu.knowledge.openai_provider import OpenAIProvider
from remgu.knowledge.mistral_provider import MistralProvider
from remgu.knowledge.perplexity_provider import PerplexityProvider
from remgu.knowledge.ollama_provider import OllamaProvider
from remgu.knowledge.gigachat_provider import GigaChatProvider


class ProviderFactory:
    """Map explicit provider types to concrete adapters."""

    TYPES = {"openai_compatible", "deepseek", "openai", "mistral", "perplexity", "ollama", "gigachat"}

    def create(self, settings: dict[str, Any]):
        """Build one adapter from non-secret settings plus an in-memory API key.
        
        Args:
            settings: settings value used by this operation.
        
        Returns:
            The result produced by this operation: build one adapter from non-secret settings plus an in-memory API key..
        """
        provider_type = str(settings.get("type", "openai_compatible")).casefold()
        model = str(settings.get("model", ""))
        api_key = settings.get("api_key")
        base_url = settings.get("base_url")
        timeout = int(settings.get("timeout", 60))
        if not model:
            raise ValueError("LLM provider model is not configured")
        if provider_type == "ollama":
            return OllamaProvider(str(base_url or "http://localhost:11434"), model, timeout)
        if provider_type == "gigachat":
            if not api_key:
                raise ValueError("GigaChat requires an Authorization Key stored in the local key file")
            return GigaChatProvider(
                model=model, credentials=str(api_key), base_url=base_url,
                oauth_url=settings.get("oauth_url"), scope=str(settings.get("scope", "GIGACHAT_API_PERS")),
                timeout=timeout, ca_bundle=settings.get("ca_bundle"),
            )
        if provider_type == "openai_compatible":
            if not base_url:
                raise ValueError("OpenAI-compatible provider requires base_url")
            return OpenAICompatibleProvider(str(base_url), model, api_key, timeout)
        adapters = {"deepseek": DeepSeekProvider, "openai": OpenAIProvider,
                    "mistral": MistralProvider, "perplexity": PerplexityProvider}
        adapter = adapters.get(provider_type)
        if adapter is None:
            raise ValueError(f"Unsupported provider type {provider_type!r}. Supported adapters: {', '.join(sorted(self.TYPES))}.")
        return adapter(model=model, api_key=api_key, base_url=base_url, timeout=timeout)

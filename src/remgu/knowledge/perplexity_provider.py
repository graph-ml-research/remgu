# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Provider adapter: Perplexity chat-completions API adapter."""
from __future__ import annotations
from remgu.knowledge.openai_compatible_provider import OpenAICompatibleProvider


class PerplexityProvider(OpenAICompatibleProvider):
    """Use the provider's documented OpenAI-compatible chat-completions endpoint."""

    DEFAULT_BASE_URL = "https://api.perplexity.ai"

    def __init__(self, model: str, api_key: str | None = None, base_url: str | None = None,
                 timeout: int = 60) -> None:
        """Configure the provider model, credentials and optional endpoint override."""
        super().__init__(base_url or self.DEFAULT_BASE_URL, model, api_key, timeout)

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
        """Configure the provider model, credentials and optional endpoint override.
        
        Args:
            model: model value used by this operation.
            api_key: api key value used by this operation. Optional; defaults to the configured value.
            base_url: base url value used by this operation. Optional; defaults to the configured value.
            timeout: Maximum time allowed for the operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        super().__init__(base_url or self.DEFAULT_BASE_URL, model, api_key, timeout)

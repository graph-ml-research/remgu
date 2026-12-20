# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Common interface for language-model provider adapters."""
from __future__ import annotations
from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Define the minimum synchronous generation contract shared by providers."""

    @abstractmethod
    def generate(self, prompt: str, temperature: float = 0.0, max_tokens: int = 4000) -> str:
        """Generate text from a prompt using the configured provider.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: generate text from a prompt using the configured provider.
        """
        raise NotImplementedError

    def generate_structured(self, prompt: str, temperature: float = 0.0,
                            max_tokens: int = 4000) -> str:
        """Request structured JSON where supported; default to prompt-constrained text.
        
        Args:
            prompt: prompt value used by this operation.
            temperature: temperature value used by this operation. Optional; defaults to the configured value.
            max_tokens: max tokens value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            str: The str produced by this operation: request structured JSON where supported; default to prompt-constrained text.
        """
        return self.generate(prompt, temperature, max_tokens)

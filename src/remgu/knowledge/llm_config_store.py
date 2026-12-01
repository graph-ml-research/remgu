# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Local LLM configuration and secret storage."""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any
import yaml


class LLMConfigStore:
    """Keep provider settings in the project and API keys outside the repository."""

    def __init__(self, base_path: str | Path = ".research", config_home: str | Path | None = None) -> None:
        """Initialize project config and user-level secret locations."""
        self.base_path = Path(base_path)
        self.config_path = self.base_path / "llm.yaml"
        self.secret_path = Path(config_home or Path.home() / ".config" / "remgu") / "keys.yaml"

    def read_config(self) -> dict[str, Any]:
        """Read non-secret provider settings."""
        if not self.config_path.exists():
            return {"default_provider": None, "providers": {}, "tasks": {}}
        return yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}

    def configure(self, provider: str, base_url: str, model: str, api_key: str | None = None,
                  provider_type: str = "openai_compatible") -> None:
        """Persist provider settings and an optional API key without exposing it in project files."""
        config = self.read_config()
        config.setdefault("providers", {})[provider] = {"type": provider_type, "base_url": base_url.rstrip("/"), "model": model}
        config["default_provider"] = provider
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        if api_key:
            secrets = {}
            if self.secret_path.exists():
                secrets = yaml.safe_load(self.secret_path.read_text(encoding="utf-8")) or {}
            secrets[provider] = api_key
            self.secret_path.parent.mkdir(parents=True, exist_ok=True)
            self.secret_path.write_text(yaml.safe_dump(secrets, allow_unicode=True), encoding="utf-8")
            try:
                os.chmod(self.secret_path, 0o600)
            except OSError:
                pass

    def get_key(self, provider: str) -> str | None:
        """Return a configured secret without ever serializing it into diagnostics."""
        if not self.secret_path.exists():
            return None
        secrets = yaml.safe_load(self.secret_path.read_text(encoding="utf-8")) or {}
        return secrets.get(provider)

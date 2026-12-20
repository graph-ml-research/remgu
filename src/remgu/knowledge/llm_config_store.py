# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Local provider configuration and owner-only API-key storage."""
from __future__ import annotations
import os
import math
import re
from pathlib import Path
from typing import Any
import yaml


class LLMConfigStore:
    """Keep non-secret settings in the workspace and API keys outside the repository."""

    def __init__(self, base_path: str | Path = ".research", config_home: str | Path | None = None) -> None:
        """Initialize project configuration and user-level secret locations.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
            config_home: config home value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.config_path = self.base_path / "llm.yaml"
        self.secret_path = Path(config_home or Path.home() / ".config" / "remgu") / "keys.yaml"

    def read_config(self) -> dict[str, Any]:
        """Read non-secret provider settings.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: read non-secret provider settings.
        """
        if not self.config_path.exists():
            return {"default_provider": None, "providers": {}, "tasks": {}, "fallback": {"enabled": False, "providers": []}}
        data = yaml.safe_load(self.config_path.read_text(encoding="utf-8")) or {}
        data.setdefault("providers", {})
        data.setdefault("tasks", {})
        data.setdefault("fallback", {"enabled": False, "providers": []})
        return data

    def configure(self, provider: str, base_url: str, model: str, api_key: str | None = None,
                  provider_type: str = "openai_compatible", tasks: dict[str, str] | None = None,
                  generation: dict[str, Any] | None = None,
                  provider_options: dict[str, Any] | None = None) -> None:
        """Persist provider settings and an optional API key outside the project.
        
        Args:
            provider: Provider used for the operation.
            base_url: base url value used by this operation.
            model: model value used by this operation.
            api_key: api key value used by this operation. Optional; defaults to the configured value.
            provider_type: provider type value used by this operation. Optional; defaults to the configured value.
            tasks: tasks value used by this operation. Optional; defaults to the configured value.
            generation: generation value used by this operation. Optional; defaults to the configured value.
            provider_options: provider options value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        config = self.read_config()
        config.setdefault("providers", {})[provider] = {
            "type": provider_type, "base_url": base_url.rstrip("/"), "model": model,
            "generation": generation or {}, **(provider_options or {}),
        }
        config["default_provider"] = provider
        if tasks:
            config.setdefault("tasks", {}).update(tasks)
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        if api_key:
            secrets: dict[str, Any] = {}
            if self.secret_path.exists():
                secrets = yaml.safe_load(self.secret_path.read_text(encoding="utf-8")) or {}
            secrets[provider] = api_key
            self.secret_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.secret_path.with_suffix(".tmp")
            temporary.write_text(yaml.safe_dump(secrets, allow_unicode=True), encoding="utf-8")
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
            temporary.replace(self.secret_path)
            try:
                os.chmod(self.secret_path, 0o600)
            except OSError:
                pass

    def configure_fallback(self, enabled: bool, providers: list[str] | None = None) -> None:
        """Enable fallback only through an explicit user configuration.
        
        Args:
            enabled: enabled value used by this operation.
            providers: providers value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        config = self.read_config()
        config["fallback"] = {"enabled": bool(enabled), "providers": list(providers or [])}
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def get_provider(self, provider: str | None = None) -> dict[str, Any]:
        """Return provider settings and a secret separately for runtime use.
        
        Args:
            provider: Provider used for the operation. Optional; defaults to the configured value.
        
        Returns:
            dict[str, Any]: Provider settings and a secret separately for runtime use.
        """
        config = self.read_config()
        selected = provider or config.get("default_provider")
        if not selected or selected not in config.get("providers", {}):
            raise KeyError(f"No configured LLM provider: {selected}")
        settings = dict(config["providers"][selected])
        settings["name"] = selected
        settings["api_key"] = self.get_key(selected)
        return settings

    def configure_limits(self, max_requests_per_day: int | None = None,
                         max_tokens_per_request: int | None = None,
                         max_cost_per_day: float | None = None,
                         cost_currency: str | None = None) -> None:
        """Update supplied limits while preserving other configured limits.
        
        Args:
            max_requests_per_day: max requests per day value used by this operation. Optional; defaults to the configured value.
            max_tokens_per_request: max tokens per request value used by this operation. Optional; defaults to the configured value.
            max_cost_per_day: max cost per day value used by this operation. Optional; defaults to the configured value.
            cost_currency: cost currency value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if max_requests_per_day is not None and max_requests_per_day < 1:
            raise ValueError("max_requests_per_day must be positive")
        if max_tokens_per_request is not None and max_tokens_per_request < 1:
            raise ValueError("max_tokens_per_request must be positive")
        if max_cost_per_day is not None and (
            not math.isfinite(max_cost_per_day) or max_cost_per_day <= 0
        ):
            raise ValueError("max_cost_per_day must be a finite positive number")
        if cost_currency is not None and not re.fullmatch(r"[A-Za-z]{3}", cost_currency):
            raise ValueError("cost_currency must be a three-letter currency code")
        config = self.read_config()
        limits = config.setdefault("limits", {})
        if max_requests_per_day is not None:
            limits["max_requests_per_day"] = max_requests_per_day
        if max_tokens_per_request is not None:
            limits["max_tokens_per_request"] = max_tokens_per_request
        if max_cost_per_day is not None:
            limits["max_cost_per_day"] = max_cost_per_day
            limits["cost_currency"] = (cost_currency or limits.get("cost_currency") or "USD").upper()
        elif cost_currency is not None:
            limits["cost_currency"] = cost_currency.upper()
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.config_path.with_suffix(".yaml.tmp")
        temporary.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(self.config_path)

    def clear_limits(self) -> None:
        """Remove all request, token and monetary limits from the project configuration.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        config = self.read_config()
        config["limits"] = {}
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.config_path.with_suffix(".yaml.tmp")
        temporary.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(self.config_path)

    def configure_pricing(self, provider: str, model: str,
                          input_cost_per_million: float, output_cost_per_million: float,
                          currency: str = "USD") -> None:
        """Store user-supplied provider/model token prices for local cost accounting.
        
        Args:
            provider: Provider used for the operation.
            model: model value used by this operation.
            input_cost_per_million: input cost per million value used by this operation.
            output_cost_per_million: output cost per million value used by this operation.
            currency: currency value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if not provider.strip() or not model.strip():
            raise ValueError("provider and model must be non-empty")
        if any(not math.isfinite(value) or value < 0
               for value in (input_cost_per_million, output_cost_per_million)):
            raise ValueError("Token prices must be finite non-negative numbers")
        if not re.fullmatch(r"[A-Za-z]{3}", currency):
            raise ValueError("currency must be a three-letter currency code")
        config = self.read_config()
        pricing = config.setdefault("pricing", {})
        provider_prices = pricing.setdefault(provider, {})
        provider_prices[model] = {
            "input_per_million": float(input_cost_per_million),
            "output_per_million": float(output_cost_per_million),
            "currency": currency.upper(),
        }
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.config_path.with_suffix(".yaml.tmp")
        temporary.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
        temporary.replace(self.config_path)

    def secret_permissions_secure(self) -> bool:
        """Return whether the key file is owner-only on platforms with Unix permissions.
        
        Returns:
            bool: Whether the key file is owner-only on platforms with Unix permissions.
        """
        if not self.secret_path.exists():
            return True
        if os.name == "nt":
            return True
        try:
            return (self.secret_path.stat().st_mode & 0o777) == 0o600
        except OSError:
            return False

    def get_key(self, provider: str) -> str | None:
        """Read one API key without exposing it through configuration serialization.
        
        Args:
            provider: Provider used for the operation.
        
        Returns:
            str | None: The str | None produced by this operation: read one API key without exposing it through configuration serialization.
        """
        if not self.secret_path.exists():
            return None
        try:
            secrets = yaml.safe_load(self.secret_path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise RuntimeError("Could not read the local LLM key file") from exc
        return secrets.get(provider)

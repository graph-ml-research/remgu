# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Execute persisted LLM requests with recovery, quota handling and explicit fallback."""
from __future__ import annotations
from pathlib import Path
from typing import Any
import math
import re
import sys
from remgu.knowledge.llm_config_store import LLMConfigStore
from remgu.knowledge.llm_request_queue import LLMRequestQueue
from remgu.knowledge.provider_factory import ProviderFactory


class LLMRequestRunner:
    """Dispatch queued requests and persist raw responses separately from canonical data."""

    def __init__(self, base_path: str | Path = ".research", config_store: LLMConfigStore | None = None,
                 factory: ProviderFactory | None = None) -> None:
        """Bind queue, configuration and provider construction to a workspace.
        
        Args:
            base_path: base path value used by this operation. Optional; defaults to the configured value.
            config_store: config store value used by this operation. Optional; defaults to the configured value.
            factory: factory value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.base_path = Path(base_path)
        self.queue = LLMRequestQueue(base_path)
        self.queue.recover_interrupted()
        self.config = config_store or LLMConfigStore(base_path)
        self.factory = factory or ProviderFactory()
        self.response_root = self.base_path / "knowledge" / "llm" / "responses"

    def run_one(self, request_id: str) -> str:
        """Run one pending request; preserve it on all provider failures.
        
        Args:
            request_id: request id value used by this operation.
        
        Returns:
            str: The str produced by this operation: run one pending request; preserve it on all provider failures.
        """
        record = self.queue.get(request_id)
        if record is None:
            raise KeyError(f"LLM request not found: {request_id}")
        if record.get("status") not in {"pending", "failed", "waiting_for_quota"}:
            raise ValueError(f"Request is not runnable from status {record.get('status')}")
        settings = self.config.read_config()
        original_provider = str(record["provider"])
        fallback = settings.get("fallback", {}) or {}
        providers = [original_provider]
        if fallback.get("enabled") and not record.get("input", {}).get("private", False):
            allowed = [str(name) for name in fallback.get("providers", [])]
            providers.extend(name for name in allowed if name != original_provider)
        last_error = "No provider attempt was made"
        for provider_name in providers:
            try:
                provider_settings = self.config.get_provider(provider_name)
                payload = record.get("input", {})
                prompt = str(payload.get("prompt", ""))
                if not prompt:
                    raise ValueError("Queued LLM request has an empty prompt")
                generation = provider_settings.get("generation", {}) or {}
                temperature = float(payload.get("temperature", generation.get("temperature", 0.0)))
                max_tokens = int(payload.get("max_tokens", generation.get("max_tokens", 4000)))
                if max_tokens < 1:
                    raise ValueError("max_tokens must be positive")
                if not 0.0 <= temperature <= 2.0:
                    raise ValueError("temperature must be between 0.0 and 2.0")
                model_name = str(provider_settings["model"])
                input_tokens = self._estimate_tokens(prompt)
                estimated_cost, estimate_currency = self._estimate_cost(
                    settings, provider_name, model_name, input_tokens, max_tokens
                )
                cost_text = (f"{estimated_cost:.6f} {estimate_currency}"
                             if estimated_cost is not None else "unknown (no complete tariff)")
                print(
                    f"LLM preflight estimate: input≈{input_tokens} tokens, "
                    f"output≤{max_tokens} tokens, cost≈{cost_text}",
                    file=sys.stderr, flush=True,
                )
                self._check_limits(record, settings, max_tokens, provider_name, model_name)
                provider = self.factory.create(provider_settings)
                self.queue.update_status(request_id, "running")
                if payload.get("structured") and hasattr(provider, "generate_structured"):
                    response = provider.generate_structured(prompt, temperature, max_tokens)
                else:
                    response = provider.generate(prompt, temperature, max_tokens)
                response_path = self.response_root / f"{request_id}.txt"
                self.response_root.mkdir(parents=True, exist_ok=True)
                response_path.write_text(response, encoding="utf-8")
                usage = self._normalize_usage(getattr(provider, "last_usage", None))
                pricing = ((settings.get("pricing", {}) or {}).get(provider_name, {}) or {}).get(
                    str(provider_settings["model"]), {}
                )
                cost = None
                cost_currency = None
                cost_unknown = False
                if pricing and usage:
                    cost_currency = str(pricing.get("currency", "USD")).upper()
                    cost = (
                        usage["prompt_tokens"] * float(pricing.get("input_per_million", 0.0))
                        + usage["completion_tokens"] * float(pricing.get("output_per_million", 0.0))
                    ) / 1_000_000
                else:
                    cost_unknown = True
                    if pricing:
                        cost_currency = str(pricing.get("currency", "USD")).upper()
                    elif (settings.get("limits", {}) or {}).get("max_cost_per_day") is not None:
                        cost_currency = str((settings.get("limits", {}) or {}).get("cost_currency", "USD")).upper()
                self.queue.update_status(
                    request_id, "completed", response_file=str(response_path),
                    provider_used=provider_name, model_used=str(provider_settings["model"]),
                    usage=usage, cost=cost, cost_currency=cost_currency, cost_unknown=cost_unknown,
                )
                return response
            except Exception as exc:
                last_error = self._safe_error(str(exc))
                quota = any(token in last_error.casefold() for token in (
                    "quota", "rate limit", "http 429", "insufficient_quota",
                    "max_requests_per_day", "max_tokens_per_request", "max_cost_per_day",
                    "pricing for provider", "usage; cannot enforce",
                ))
                if quota and provider_name == providers[-1]:
                    self.queue.update_status(request_id, "waiting_for_quota", last_error)
                elif provider_name == providers[-1]:
                    self.queue.update_status(request_id, "failed", last_error)
        raise RuntimeError(f"LLM request {request_id} was preserved in the queue: {last_error}")

    def dispatch_pending(self, limit: int = 10) -> dict[str, list[str]]:
        """Run a bounded batch of pending requests and collect outcomes.
        
        Args:
            limit: Maximum number of items or characters to process. Optional; defaults to the configured value.
        
        Returns:
            dict[str, list[str]]: The dict[str, list[str]] produced by this operation: run a bounded batch of pending requests and collect outcomes.
        """
        if limit < 1:
            raise ValueError("limit must be positive")
        outcome = {"completed": [], "failed": [], "waiting_for_quota": []}
        for record in [item for item in self.queue.list() if item.get("status") == "pending"][:limit]:
            request_id = str(record["id"])
            try:
                self.run_one(request_id)
                outcome["completed"].append(request_id)
            except RuntimeError:
                current = self.queue.get(request_id) or {}
                outcome[str(current.get("status", "failed"))].append(request_id)
        return outcome

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Estimate input tokens from text length without a tokenizer dependency.

        Args:
            text: Prompt text whose token count should be approximated.

        Returns:
            int: Approximate token count using four characters per token.
        """
        return max(1, math.ceil(len(text) / 4))

    @staticmethod
    def _estimate_cost(config: dict[str, Any], provider: str, model: str,
                       input_tokens: int, output_tokens: int) -> tuple[float | None, str | None]:
        """Estimate request cost when both token prices are configured.

        Args:
            config: Provider configuration containing optional pricing entries.
            provider: Selected provider identifier.
            model: Selected model identifier.
            input_tokens: Approximate number of input tokens.
            output_tokens: Maximum requested output tokens.

        Returns:
            tuple[float | None, str | None]: Estimated cost and currency, or unknown values.
        """
        pricing = ((config.get("pricing", {}) or {}).get(provider, {}) or {}).get(model)
        if not isinstance(pricing, dict):
            return None, None
        if "input_per_million" not in pricing or "output_per_million" not in pricing:
            return None, None
        cost = (input_tokens * float(pricing["input_per_million"])
                + output_tokens * float(pricing["output_per_million"])) / 1_000_000
        return cost, str(pricing.get("currency", "USD")).upper()

    def _check_limits(self, record: dict[str, Any], config: dict[str, Any], max_tokens: int,
                      provider_name: str, model: str) -> None:
        """Enforce daily request, output-token and priced-usage limits.
        
        Args:
            record: record value used by this operation.
            config: Configuration used by the component.
            max_tokens: max tokens value used by this operation.
            provider_name: provider name value used by this operation.
            model: model value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date()
        limits = config.get("limits", {}) or {}
        token_limit = limits.get("max_tokens_per_request")
        if token_limit is not None and max_tokens > int(token_limit):
            raise ValueError(f"Configured max_tokens_per_request limit exceeded ({max_tokens} > {token_limit})")
        request_limit = limits.get("max_requests_per_day")
        if request_limit is not None:
            dispatched = 0
            for item in self.queue.list():
                for timestamp in item.get("attempt_timestamps", []):
                    try:
                        attempted_date = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).date()
                    except ValueError:
                        continue
                    if attempted_date == today:
                        dispatched += 1
            if dispatched >= int(request_limit):
                raise ValueError(f"Configured max_requests_per_day limit reached ({request_limit})")
        cost_limit = limits.get("max_cost_per_day")
        if cost_limit is not None:
            currency = str(limits.get("cost_currency", "USD")).upper()
            pricing = ((config.get("pricing", {}) or {}).get(provider_name, {}) or {}).get(model)
            if not isinstance(pricing, dict):
                raise ValueError(
                    f"Pricing for provider {provider_name!r} and model {model!r} is required to enforce max_cost_per_day"
                )
            if str(pricing.get("currency", "USD")).upper() != currency:
                raise ValueError(f"Pricing currency must match configured daily cost currency {currency}")
            total_cost = 0.0
            for item in self.queue.list():
                timestamp = item.get("cost_timestamp")
                if not timestamp:
                    continue
                try:
                    cost_date = datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).date()
                except ValueError:
                    continue
                if cost_date != today:
                    continue
                if item.get("cost_unknown"):
                    raise ValueError("A completed request has unknown usage; cannot enforce max_cost_per_day safely")
                if item.get("cost") is not None and str(item.get("cost_currency", currency)).upper() == currency:
                    total_cost += float(item["cost"])
            if total_cost >= float(cost_limit):
                raise ValueError(f"Configured max_cost_per_day limit reached ({total_cost:.6f} {currency})")

    @staticmethod
    def _normalize_usage(usage: Any) -> dict[str, int] | None:
        """Normalize common provider usage counters to prompt/completion token counts.
        
        Args:
            usage: usage value used by this operation.
        
        Returns:
            dict[str, int] | None: The dict[str, int] | None produced by this operation: normalize common provider usage counters to prompt/completion token counts.
        """
        if not isinstance(usage, dict):
            return None
        prompt = usage.get("prompt_tokens", usage.get("input_tokens", usage.get("prompt_eval_count")))
        completion = usage.get("completion_tokens", usage.get("output_tokens", usage.get("eval_count")))
        try:
            if prompt is None or completion is None:
                return None
            return {"prompt_tokens": max(0, int(prompt)),
                    "completion_tokens": max(0, int(completion))}
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_error(message: str) -> str:
        """Redact common bearer/API-key patterns from provider diagnostics.
        
        Args:
            message: message value used by this operation.
        
        Returns:
            str: The str produced by this operation: redact common bearer/API-key patterns from provider diagnostics.
        """
        value = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*", r"\1[REDACTED]", message)
        value = re.sub(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", value)
        return value[:1000]

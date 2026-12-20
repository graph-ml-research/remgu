# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable
import time


class ProviderRetryPolicy:
    """Provider-local retry and rate-limit policy honoring Retry-After."""

    def __init__(self, max_attempts: int = 3, base_delay: float = 0.25, max_delay: float = 30.0,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        """Init.
        
        Args:
            max_attempts: max attempts value used by this operation. Optional; defaults to the configured value.
            base_delay: base delay value used by this operation. Optional; defaults to the configured value.
            max_delay: max delay value used by this operation. Optional; defaults to the configured value.
            sleep: sleep value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.max_attempts, self.base_delay, self.max_delay, self.sleep = max_attempts, base_delay, max_delay, sleep

    @staticmethod
    def retry_after(value: str | None, now: datetime | None = None) -> float | None:
        """Retry after.
        
        Args:
            value: value value used by this operation.
            now: now value used by this operation. Optional; defaults to the configured value.
        
        Returns:
            float | None: The float | None produced by this operation: retry after.
        """
        if not value: return None
        try: return max(0.0, float(value))
        except ValueError:
            try:
                target = parsedate_to_datetime(value); current = now or datetime.now(timezone.utc)
                if target.tzinfo is None: target = target.replace(tzinfo=timezone.utc)
                return max(0.0, (target-current).total_seconds())
            except (TypeError, ValueError, OverflowError): return None

    def run(self, operation: Callable[[], Any], *, retryable: Callable[[Exception], bool] | None = None,
            retry_after: Callable[[Exception], str | None] | None = None) -> Any:
        """Run.
        
        Args:
            operation: operation value used by this operation.
            retryable: retryable value used by this operation.
            retry_after: retry after value used by this operation.
        
        Returns:
            Any: The Any produced by this operation: run.
        """
        for attempt in range(self.max_attempts):
            try: return operation()
            except Exception as exc:
                if attempt+1 >= self.max_attempts or (retryable and not retryable(exc)): raise
                delay = self.retry_after(retry_after(exc) if retry_after else None)
                self.sleep(min(self.max_delay, delay if delay is not None else self.base_delay*(2**attempt)))
        raise RuntimeError("unreachable")

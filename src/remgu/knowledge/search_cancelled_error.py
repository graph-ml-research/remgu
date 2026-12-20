from __future__ import annotations

from threading import Event


class SearchCancelledError(RuntimeError):
    """Raised when a cooperative search operation observes cancellation."""

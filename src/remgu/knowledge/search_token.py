from __future__ import annotations

from threading import Event

from .search_cancelled_error import SearchCancelledError

class SearchCancellationToken:
    """Cooperative cancellation token shared by parallel provider operations."""
    def __init__(self) -> None: self._event = Event()
    def cancel(self) -> None: self._event.set()
    @property
    def cancelled(self) -> bool: return self._event.is_set()
    def raise_if_cancelled(self) -> None:
        if self.cancelled: raise SearchCancelledError("Search was cancelled")

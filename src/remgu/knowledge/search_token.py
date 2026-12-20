from __future__ import annotations

from threading import Event

from .search_cancelled_error import SearchCancelledError


class SearchCancellationToken:
    """Cooperative cancellation token shared by parallel provider operations."""

    def __init__(self) -> None:
        """Initialize the cancellation event.

        Returns:
            None: No value is returned; the method initializes the cancellation state.
        """
        self._event = Event()

    def cancel(self) -> None:
        """Mark the operation as cancelled.

        Returns:
            None: No value is returned; the cancellation event is set.
        """
        self._event.set()

    @property
    def cancelled(self) -> bool:
        """Check whether cancellation has been requested.

        Returns:
            bool: ``True`` if cancellation was requested; otherwise ``False``.
        """
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        """Raise if cancelled.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if self.cancelled: raise SearchCancelledError("Search was cancelled")

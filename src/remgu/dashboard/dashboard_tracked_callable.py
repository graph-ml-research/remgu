# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Callable decorator used to run training functions inside a dashboard session."""
from __future__ import annotations

from functools import update_wrapper
from collections.abc import Callable, Mapping
from typing import Any


class DashboardTrackedCallable:
    """Wrap a training callable so dashboard tracking surrounds its execution."""

    def __init__(self, server: Any, function: Callable[..., Any] | None = None,
                 *, metrics: Callable[[], Mapping[str, Any]] | None = None,
                 interval: float = 1.0) -> None:
        """Store the dashboard, optional decorated function, and sampling settings.

        Args:
            server: DashboardServer instance managing the tracking session.
            function: Function being decorated; omitted for the initial decorator object.
            metrics: Optional callback returning metrics to publish during execution.
            interval: Number of seconds between resource samples.

        Returns:
            None: Initializes the callable decorator without executing the target function.
        """
        self.server = server
        self.function = function
        self.metrics = metrics
        self.interval = interval
        if function is not None:
            update_wrapper(self, function)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        """Decorate a function or execute the already-decorated function.

        Args:
            *args: Positional arguments passed to the decorated function.
            **kwargs: Keyword arguments passed to the decorated function.

        Returns:
            Any: The decorator object when receiving a function, otherwise the function result.
        """
        if self.function is None:
            if len(args) != 1 or not callable(args[0]) or kwargs:
                raise TypeError("Dashboard decorator expects exactly one callable")
            return type(self)(self.server, args[0], metrics=self.metrics, interval=self.interval)
        with self.server.run(metrics=self.metrics, interval=self.interval):
            return self.function(*args, **kwargs)

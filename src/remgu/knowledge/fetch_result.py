# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Result value returned by SafeURLFetcher."""
from dataclasses import dataclass


@dataclass
class FetchResult:
    'FetchResult. Describes the responsibility and role of this class.'
    url: str
    status: int
    content: bytes
    content_type: str

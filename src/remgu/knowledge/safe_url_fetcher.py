"""Bounded HTTP retrieval with DNS validation and transport-level IP pinning."""

from __future__ import annotations

from ipaddress import ip_address

from urllib.parse import urlparse, urljoin

from urllib.request import Request

from urllib.error import HTTPError

import http.client

import socket

import ssl

from remgu.knowledge.fetch_result import FetchResult

from .pinned_https_connection import _PinnedHTTPSConnection
from .safe_url_fetcher_impl import SafeURLFetcher

__all__ = ['_PinnedHTTPSConnection', 'SafeURLFetcher']

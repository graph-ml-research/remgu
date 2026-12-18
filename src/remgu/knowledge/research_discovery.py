"""Additive Research Discovery services: materials, representations and external search.

The module is deliberately file-backed and uses only the Python standard library
plus the project's existing PyYAML dependency.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

from datetime import datetime, timezone, timedelta

from hashlib import sha256

from pathlib import Path

from typing import Any, Callable

from urllib.parse import quote, urlparse

from urllib.request import Request, urlopen

from urllib.error import URLError, HTTPError

import json

import re

import time

import yaml

MATERIAL_TYPES = {"paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"}

PROVIDERS = ("openalex", "crossref", "semantic_scholar")

def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

def _slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower()).strip("-.")
    if not value:
        raise ValueError("ID must contain letters or digits")
    return value

from .research_material_manager import ResearchMaterialManager
from .publication_search_impl import PublicationSearch

__all__ = ['ResearchMaterialManager', 'PublicationSearch']

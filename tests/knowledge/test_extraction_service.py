"""Tests for structured extraction into proposals without canonical mutation."""

import json

import tempfile

import unittest

from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.extraction_service import ExtractionService

from .fake_extraction_runner import FakeRunner
from .test_extraction_service_cases import TestExtractionService

__all__ = ['FakeRunner', 'TestExtractionService']

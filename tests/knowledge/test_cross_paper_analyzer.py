"""Tests for cross-paper comparison proposals."""

import json

import tempfile

import unittest

from pathlib import Path

from remgu.knowledge.knowledge_store import KnowledgeStore

from remgu.knowledge.llm_config_store import LLMConfigStore

from remgu.knowledge.extraction_service import ExtractionService

from remgu.knowledge.cross_paper_analyzer import CrossPaperAnalyzer

from .fake_cross_paper_runner import FakeRunner
from .test_cross_paper_analyzer_cases import TestCrossPaperAnalyzer

__all__ = ['FakeRunner', 'TestCrossPaperAnalyzer']

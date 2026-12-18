"""Tests for the ResearchCli command interface."""

from __future__ import annotations

import contextlib

import io

import importlib

import sys

import tempfile

import unittest

from pathlib import Path

from typing import Any

import yaml

from remgu.research_cli import main

from remgu import Experiment

from remgu.models import Motivation

from .test_research_cli import TestResearchCli
from .test_research_publication_cli import TestResearchPublicationCli

__all__ = ['TestResearchCli', 'TestResearchPublicationCli']

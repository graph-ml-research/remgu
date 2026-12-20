import sys
import types
import unittest
from unittest.mock import Mock, patch
from remgu import ArchitectureAdapter, ModelAdapter


class Module:
            def named_modules(self):
                return [('', self), ('layer', object())]

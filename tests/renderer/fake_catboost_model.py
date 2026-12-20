import unittest

from remgu import CatBoostArchitectureAdapter


class FakeCatBoost:
    tree_count_ = 100

import unittest

from remgu import KerasArchitectureAdapter


class FakeLayer:
    def __init__(self, name): self.name = name

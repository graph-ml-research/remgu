import unittest

from remgu import TorchArchitectureAdapter

from .fake_torch_layer import FakeLayer


class FakeModule:
    def named_modules(self):
        return [('', self), ('encoder', FakeLayer()), ('encoder.projection', FakeLayer())]

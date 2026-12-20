import unittest

from remgu import KerasArchitectureAdapter

from .fake_keras_layer import FakeLayer


class FakeModel:
    layers = [FakeLayer('input'), FakeLayer('encoder'), FakeLayer('head')]

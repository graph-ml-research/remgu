import unittest

from remgu import Word2VecArchitectureAdapter

from .fake_word2vec_vectors import FakeVectors


class FakeWord2Vec:
    wv = FakeVectors()

import unittest

from remgu import SpacyPipelineArchitectureAdapter


class FakeNlp:
    pipe_names = ['tok2vec', 'tagger', 'parser']

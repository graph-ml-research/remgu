import unittest
from remgu import Probe


class Adapter:
            def get_probe_data(self):
                return {'gradient_norm': 0.5}

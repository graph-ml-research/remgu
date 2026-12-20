import unittest
from remgu import CitationService


class TestCitationService(unittest.TestCase):
    def test_builds_both_directions_and_shared_refs(self):
        service=CitationService()
        graph=service.build_graph('root',[{'doi':'in'}],[{'doi':'out'}])
        self.assertEqual(len(graph['edges']),2)
        self.assertEqual(service.shared_references(['a','b'],['b','c']),['b'])

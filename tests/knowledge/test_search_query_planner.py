import unittest
from remgu import SearchQueryPlanner


class TestSearchQueryPlanner(unittest.TestCase):
    def test_expands_query(self):
        queries = SearchQueryPlanner().plan('graph learning', concepts=['GNN'], methods=['contrastive'])
        self.assertEqual(len(queries), 4)
        self.assertIn('"GNN"', queries)

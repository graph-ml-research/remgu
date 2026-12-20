import unittest
from remgu import ExplainableRanker


class TestExplainableRanker(unittest.TestCase):
    def test_returns_factor_explanation(self):
        ranked=ExplainableRanker().rank([{'title':'Graph learning','abstract':'GNN','full_text_available':True}],['graph','GNN'])
        self.assertGreater(ranked[0]['ranking_score'],0)
        self.assertIn('title_match',ranked[0]['ranking_factors'])

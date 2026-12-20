import unittest
from remgu import OpenReviewAdapter


class TestOpenReviewAdapter(unittest.TestCase):
    def test_filters_by_venue_and_year(self):
        payload={'notes':[{'id':'n1','content':{'title':{'value':'Paper'},'venue':{'value':'ICLR'},'year':{'value':'2025'}}}]}
        adapter=OpenReviewAdapter(transport=lambda *a:payload)
        self.assertEqual(len(adapter.search('Paper',venue='ICLR',year=2025)),1)
        self.assertEqual(adapter.search('Paper',venue='NeurIPS'),[])

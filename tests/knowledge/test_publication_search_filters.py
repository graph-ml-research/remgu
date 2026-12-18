import tempfile

import threading

import unittest

from remgu import PublicationSearch

class TestPublicationSearchAdvancedFilters(unittest.TestCase):
    def test_multi_query_and_filters_are_recorded(self):
        import tempfile
        from remgu import PublicationSearch
        def transport(url, timeout):
            if 'openalex' in url:
                return {'results':[{'title':'Graph learning','authorships':[{'author':{'display_name':'Ada Lovelace'}}], 'publication_year':2024,'doi':'https://doi.org/10.1/graph','abstract_inverted_index':{'graph':[0],'learning':[1]}}]}
            if 'crossref' in url: return {'message':{'items':[]}}
            return {'data':[]}
        with tempfile.TemporaryDirectory() as tmp:
            result=PublicationSearch(tmp,transport=transport).search('graph',providers=('openalex',),author='Ada',year_from=2020,concepts=['GNN'])
            self.assertEqual(len(result['planned_queries']),3)
            self.assertEqual(len(result['results']),1)

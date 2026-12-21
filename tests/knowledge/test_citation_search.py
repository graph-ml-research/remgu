import unittest
from unittest.mock import Mock
from remgu import CitationSearch


class TestCitationSearch(unittest.TestCase):
    def test_retrieves_reference_records(self):
        payload={'data':[{'citedPaper':{'paperId':'p2','title':'Cited','authors':[],'externalIds':{'DOI':'10/x'}}}]}
        result=CitationSearch(transport=lambda *a:payload).references('p1')
        self.assertEqual(result[0]['doi'],'10/x')
        self.assertEqual(result[0]['relation'],'references')

    def test_retrieves_incoming_citations(self):
        payload={'data':[{'citingPaper':{'paperId':'p3','title':'Cites root','authors':[],'externalIds':{}}}]}
        result=CitationSearch(transport=lambda *a:payload).citations('p1')
        self.assertEqual(result[0]['id'],'p3')
        self.assertEqual(result[0]['relation'],'citations')

    def test_uses_configured_fallback_provider(self):
        fail = Mock(side_effect=RuntimeError('primary unavailable'))
        fallback = lambda paper_id, relation, limit: [{'id': 'openalex-work', 'title': 'Fallback'}]
        search = CitationSearch(transport=fail, fallback_providers={'openalex': fallback})
        records = search.references('paper-1')
        self.assertEqual(records[0]['source'], 'openalex')
        self.assertEqual(search.last_provider, 'openalex')

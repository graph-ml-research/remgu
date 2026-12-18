import unittest

from remgu import DatasetSearch

class TestDatasetSearchProviderAdapters(unittest.TestCase):
    def test_zenodo_openml_and_datacite_normalize(self):
        def transport(url, timeout, headers):
            if 'zenodo' in url:
                return {'hits':{'hits':[{'id':7,'metadata':{'title':'Zenodo set','license':{'id':'CC-BY'},'version':'2'},'files':[{'size':12}],'links':{'html':'https://zenodo.org/records/7'}}]}}
            if 'openml' in url:
                return {'data':{'dataset':[{'did':3,'name':'OpenML set','licence':'CC0','size':'42','version':1}]}}
            return {'data':[{'attributes':{'doi':'10.9/data','titles':[{'title':'DataCite set'}],'url':'https://example.org','version':'v1'}}]}
        search=DatasetSearch(transport=transport)
        for provider in ('zenodo','openml','datacite'):
            with self.subTest(provider=provider):
                result=search.search('data',providers=(provider,))
                self.assertEqual(result['provider_status'][provider]['status'],'success')
                self.assertEqual(len(result['results']),1)

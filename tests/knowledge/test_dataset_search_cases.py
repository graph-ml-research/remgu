import unittest

from remgu import DatasetSearch


class TestDatasetSearch(unittest.TestCase):
    def test_huggingface_adapter_normalizes_metadata(self):
        search=DatasetSearch(transport=lambda url, timeout, headers: [{'id':'org/data','sha':'abc','cardData':{'license':'mit'}}])
        result=search.search('data',providers=('huggingface',))
        self.assertEqual(result['results'][0]['license'],'mit')
        self.assertEqual(result['results'][0]['version'],'abc')

    def test_kaggle_reports_missing_credentials(self):
        result=DatasetSearch(transport=lambda *a:[]).search('data',providers=('kaggle',))
        self.assertEqual(result['provider_status']['kaggle']['status'],'error')

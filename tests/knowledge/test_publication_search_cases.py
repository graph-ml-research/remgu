import tempfile

import threading

import unittest

from remgu import PublicationSearch


class TestPublicationSearch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def _transport_search(self, url, timeout):
        if "openalex" in url:
            return {"results": [{"title": "Graph learning", "publication_year": 2024, "doi": "https://doi.org/10.1/abc", "authorships": [], "abstract_inverted_index": {"graph": [0], "learning": [1]}}]}
        if "crossref" in url:
            return {"message": {"items": [{"title": ["Graph learning"], "DOI": "10.1/abc"}]}}
        return {"data": [{"title": "Graph learning", "year": 2024, "externalIds": {"DOI": "10.1/abc"}, "authors": []}]}

    def test_search_runs_adapters_and_persists_session(self):
        session = PublicationSearch(self.temp.name, transport=self._transport_search).search("graph learning")
        self.assertEqual(len(session["results"]), 1)
        self.assertEqual(len(session["results"][0]["sources"]), 3)
        self.assertTrue(list((__import__('pathlib').Path(self.temp.name) / "discovery" / "sessions").glob("*.yaml")))

    def _transport_concurrent(self, url, timeout):
        with self.transport_lock:
            self.started_urls.append(url)
        self.transport_barrier.wait(timeout=2)
        if "openalex" in url: return {"results": []}
        if "crossref" in url: return {"message": {"items": []}}
        return {"data": []}

    def test_search_providers_are_invoked_concurrently(self):
        self.transport_barrier = threading.Barrier(3)
        self.started_urls = []
        self.transport_lock = threading.Lock()
        session = PublicationSearch(self.temp.name, transport=self._transport_concurrent).search("parallel test")
        self.assertEqual(len(self.started_urls), 3)
        self.assertTrue(all(value["status"] == "success" for value in session["provider_status"].values()))

    def _transport_failure(self, url, timeout):
        if "openalex" in url: raise TimeoutError("simulated provider timeout")
        if "crossref" in url: return {"message": {"items": [{"title": ["Successful paper"], "DOI": "10.5/good"}]}}
        return {"data": []}

    def test_one_provider_failure_does_not_discard_others(self):
        session = PublicationSearch(self.temp.name, transport=self._transport_failure).search("successful paper")
        self.assertEqual(session["provider_status"]["openalex"]["status"], "error")
        self.assertEqual(session["provider_status"]["crossref"]["status"], "success")
        self.assertEqual(session["results"][0]["title"], "Successful paper")

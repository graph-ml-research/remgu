import tempfile

import threading

import unittest

from remgu import PublicationSearch

class TestPublicationSearch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def test_search_runs_adapters_and_persists_session(self):
        def transport(url, timeout):
            if "openalex" in url:
                return {"results": [{"title": "Graph learning", "publication_year": 2024, "doi": "https://doi.org/10.1/abc", "authorships": [], "abstract_inverted_index": {"graph": [0], "learning": [1]}}]}
            if "crossref" in url:
                return {"message": {"items": [{"title": ["Graph learning"], "DOI": "10.1/abc"}]}}
            return {"data": [{"title": "Graph learning", "year": 2024, "externalIds": {"DOI": "10.1/abc"}, "authors": []}]}
        session = PublicationSearch(self.temp.name, transport=transport).search("graph learning")
        self.assertEqual(len(session["results"]), 1)
        self.assertEqual(len(session["results"][0]["sources"]), 3)
        self.assertTrue(list((__import__('pathlib').Path(self.temp.name) / "discovery" / "sessions").glob("*.yaml")))

    def test_search_providers_are_invoked_concurrently(self):
        barrier = threading.Barrier(3)
        started = []
        lock = threading.Lock()
        def transport(url, timeout):
            with lock:
                started.append(url)
            barrier.wait(timeout=2)
            if "openalex" in url: return {"results": []}
            if "crossref" in url: return {"message": {"items": []}}
            return {"data": []}
        session = PublicationSearch(self.temp.name, transport=transport).search("parallel test")
        self.assertEqual(len(started), 3)
        self.assertTrue(all(value["status"] == "success" for value in session["provider_status"].values()))

    def test_one_provider_failure_does_not_discard_others(self):
        def transport(url, timeout):
            if "openalex" in url: raise TimeoutError("simulated provider timeout")
            if "crossref" in url: return {"message": {"items": [{"title": ["Successful paper"], "DOI": "10.5/good"}]}}
            return {"data": []}
        session = PublicationSearch(self.temp.name, transport=transport).search("successful paper")
        self.assertEqual(session["provider_status"]["openalex"]["status"], "error")
        self.assertEqual(session["provider_status"]["crossref"]["status"], "success")
        self.assertEqual(session["results"][0]["title"], "Successful paper")

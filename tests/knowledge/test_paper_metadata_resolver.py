import json
import unittest
from unittest.mock import Mock

from remgu.knowledge.fetch_result import FetchResult
from remgu.knowledge.paper_metadata_resolver import PaperMetadataResolver


class TestPaperMetadataResolver(unittest.TestCase):
    def test_resolves_plain_arxiv_identifier(self):
        atom = b'''<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <id>https://arxiv.org/abs/2501.00663</id><title>  A Study of Graphs  </title>
        <summary>Abstract text.</summary><published>2025-01-02T00:00:00Z</published>
        <author><name>Jane Doe</name></author></entry></feed>'''
        html = b"<html><main><h1>A Study of Graphs</h1><p>Full article text with enough detail to distinguish it from the abstract and demonstrate successful HTML extraction.</p></main></html>"
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            FetchResult("https://arxiv.org/html/2501.00663", 200, html, "text/html"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(arxiv_id="2501.00663")
        self.assertEqual(result["title"], "A Study of Graphs")
        self.assertEqual(result["authors"], ["Jane Doe"])
        self.assertEqual(result["year"], 2025)
        self.assertEqual(result["source_ids"]["arxiv"], "2501.00663")
        self.assertIn("Full article text", result["text"])

    def test_resolves_doi_through_crossref(self):
        payload = {"message": {"title": ["DOI paper"], "author": [{"given": "Ada", "family": "Lovelace"}],
                              "published": {"date-parts": [[2023, 5, 1]]}, "abstract": "A short abstract."}}
        landing = b"<html><main><p>Full DOI landing page article text with enough content for extraction.</p></main></html>"
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://api.crossref.org/works/10.1234%2Fabc", 200,
                        json.dumps(payload).encode(), "application/json"),
            FetchResult("https://publisher.example/doi/abc", 200, landing, "text/html"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(doi="10.1234/abc")
        self.assertEqual(result["title"], "DOI paper")
        self.assertEqual(result["authors"], ["Ada Lovelace"])
        self.assertEqual(result["year"], 2023)
        self.assertEqual(result["url"], "https://doi.org/10.1234/abc")
        self.assertIn("Full DOI landing page", result["text"])
        self.assertEqual(result["text_source_url"], "https://publisher.example/doi/abc")

    def test_reads_publisher_html_citation_metadata(self):
        html = b'''<html><head><meta name="citation_title" content="Publisher Article">
        <meta name="citation_author" content="A. Researcher"><meta name="citation_publication_date" content="2022-04-01">
        <meta name="citation_doi" content="10.5555/xyz">
        <meta name="citation_pdf_url" content="https://link.springer.com/article.pdf"></head></html>'''
        fetcher = Mock()
        fetcher.fetch.return_value = FetchResult("https://link.springer.com/article", 200, html, "text/html")
        resolver = PaperMetadataResolver(fetcher)
        with unittest.mock.patch.object(resolver, "_fetch_representation", side_effect=RuntimeError("fixture only")):
            result = resolver.resolve(url="https://link.springer.com/article")
        self.assertEqual(result["title"], "Publisher Article")
        self.assertEqual(result["authors"], ["A. Researcher"])
        self.assertEqual(result["year"], 2022)
        self.assertEqual(result["doi"], "10.5555/xyz")
        self.assertEqual(result["additional_representations"], [{"url": "https://link.springer.com/article.pdf", "type": "pdf"}])

    def test_publisher_prefers_declared_fulltext_html_when_landing_page_is_sparse(self):
        landing = b'''<html><head><meta name="citation_title" content="Publisher Article">
        <meta name="citation_fulltext_html_url" content="https://link.springer.com/fulltext">
        <meta name="citation_pdf_url" content="https://link.springer.com/article.pdf"></head>
        <body><p>Sign in to read this article.</p></body></html>'''
        fulltext = b'''<html><main><h1>Publisher Article</h1><p>
        This is the complete article text, including the methods, results, discussion and conclusion.
        The extraction should use this representation rather than the short landing page.
        </p></main></html>'''
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://link.springer.com/article", 200, landing, "text/html"),
            FetchResult("https://link.springer.com/fulltext", 200, fulltext, "text/html"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(url="https://link.springer.com/article")
        self.assertIn("complete article text", result["text"])
        self.assertEqual(result["representation_type"], "html")
        self.assertEqual(result["text_source_url"], "https://link.springer.com/fulltext")
        self.assertEqual(result["title"], "Publisher Article")
        self.assertEqual(result["additional_representations"], [
            {"url": "https://link.springer.com/fulltext", "type": "html"},
            {"url": "https://link.springer.com/article.pdf", "type": "pdf"},
        ])

    def test_accepts_direct_pdf_and_keeps_source_url(self):
        fetcher = Mock()
        fetcher.fetch.return_value = FetchResult("https://www.elibrary.ru/download/paper.pdf", 200, b"%PDF-1.4\n", "application/pdf")
        with unittest.mock.patch("remgu.knowledge.paper_metadata_resolver.PaperMetadataResolver._pdf_metadata", return_value={}):
            result = PaperMetadataResolver(fetcher).resolve(url="https://www.elibrary.ru/download/paper.pdf")
        self.assertEqual(result["representation_type"], "pdf")
        self.assertEqual(result["url"], "https://www.elibrary.ru/download/paper.pdf")
        self.assertTrue(result["title"])

    def test_extracts_embedded_title_from_pdf_when_pdf_extra_is_installed(self):
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("pypdf extra is not installed")
        from io import BytesIO
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        writer.add_metadata({"/Title": "eLIBRARY PDF title", "/Author": "Research Author"})
        buffer = BytesIO()
        writer.write(buffer)
        fetcher = Mock()
        fetcher.fetch.return_value = FetchResult("https://www.elibrary.ru/download/article.pdf", 200,
                                                  buffer.getvalue(), "application/pdf")
        result = PaperMetadataResolver(fetcher).resolve(url="https://www.elibrary.ru/download/article.pdf")
        self.assertEqual(result["title"], "eLIBRARY PDF title")
        self.assertEqual(result["authors"], ["Research Author"])
        self.assertEqual(result["representation_type"], "pdf")


    def test_arxiv_prefers_full_text_html_after_atom_metadata(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Arxiv HTML paper</title><summary>Only the abstract.</summary>
        <published>2025-01-02T00:00:00Z</published><author><name>Jane Doe</name></author>
        </entry></feed>'''
        html = b'''<html><body><main><h1>Arxiv HTML paper</h1><p>
        Full article body with methods, experiments, results and discussion.
        This is deliberately longer than an abstract and should become the stored full text.
        </p></main></body></html>'''
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            FetchResult("https://arxiv.org/html/2501.00663", 200, html, "text/html"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(arxiv_id="2501.00663")
        self.assertIn("Full article body", result["text"])
        self.assertNotEqual(result["text"], result["abstract"])
        self.assertEqual(result["representation_type"], "html")
        self.assertEqual(result["text_source_url"], "https://arxiv.org/html/2501.00663")
        self.assertEqual(fetcher.fetch.call_count, 5)

    def test_arxiv_falls_back_to_pdf_when_html_is_unavailable(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Arxiv PDF paper</title><summary>Abstract only.</summary>
        <published>2025-01-02T00:00:00Z</published></entry></feed>'''
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            RuntimeError("HTML unavailable"),
            FetchResult("https://arxiv.org/pdf/2501.00663", 200, b"%PDF-1.4\n", "application/pdf"),
        ]
        resolver = PaperMetadataResolver(fetcher)
        with unittest.mock.patch.object(resolver, "_fetch_representation", side_effect=[
            RuntimeError("HTML unavailable"),
            {"text": "Extracted PDF full text", "representation_type": "pdf",
             "text_source_url": "https://arxiv.org/pdf/2501.00663"},
        ]):
            result = resolver.resolve(arxiv_id="2501.00663")
        self.assertEqual(result["text"], "Extracted PDF full text")
        self.assertEqual(result["representation_type"], "pdf")
        self.assertEqual(result["text_source_url"], "https://arxiv.org/pdf/2501.00663")

    def test_abstract_is_not_mislabeled_as_full_text_when_extraction_fails(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Metadata only paper</title><summary>Abstract only.</summary>
        <published>2025-01-02T00:00:00Z</published></entry></feed>'''
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            RuntimeError("HTML unavailable"), RuntimeError("PDF unavailable"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(arxiv_id="2501.00663")
        self.assertIsNone(result["text"])
        self.assertEqual(result["abstract"], "Abstract only.")
        self.assertIn("HTML unavailable", result["fetch_error"])
        self.assertIn("PDF unavailable", result["fetch_error"])


    def test_pdf_route_arxiv_url_still_fetches_html_before_pdf(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <id>https://arxiv.org/abs/2501.00663</id><title>Arxiv from PDF link</title>
        <summary>Abstract only.</summary><published>2025-01-02T00:00:00Z></published>
        <author><name>Jane Doe</name></author></entry></feed>'''
        html = b'''<html><body><main><h1>Arxiv from PDF link</h1><p>
        Full article content retrieved from HTML even though the submitted URL points to PDF.
        This confirms the provider URL shape does not dictate the preferred extraction format.
        </p></main></body></html>'''
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            FetchResult("https://arxiv.org/html/2501.00663", 200, html, "text/html"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(url="https://arxiv.org/pdf/2501.00663")
        self.assertEqual(result["source_type"], "arxiv")
        self.assertEqual(result["representation_type"], "html")
        self.assertIn("Full article content retrieved from HTML", result["text"])
        self.assertEqual(fetcher.fetch.call_args_list[1].args[0], "https://arxiv.org/html/2501.00663")

    def test_arxiv_html_url_is_recognized_as_arxiv_identifier(self):
        self.assertEqual(PaperMetadataResolver._arxiv_id("https://arxiv.org/html/2501.00663"), "2501.00663")
        self.assertEqual(PaperMetadataResolver._arxiv_id("https://arxiv.org/pdf/2501.00663.pdf"), "2501.00663")
        self.assertEqual(PaperMetadataResolver._arxiv_id("https://ar5iv.labs.arxiv.org/html/2501.00663"), "2501.00663")


    def test_bare_doi_is_recognized_without_doi_flag(self):
        payload = {"message": {"title": ["Bare DOI paper"], "author": [],
                               "published": {"date-parts": [[2024, 1, 1]]}}}
        fetcher = Mock()
        fetcher.fetch.return_value = FetchResult("https://api.crossref.org/works/10.1234%2Fabc", 200,
                                                  json.dumps(payload).encode(), "application/json")
        result = PaperMetadataResolver(fetcher).resolve(url="10.1234/abc")
        self.assertEqual(result["source_type"], "doi")
        self.assertEqual(result["doi"], "10.1234/abc")
        self.assertEqual(result["title"], "Bare DOI paper")


    def test_arxiv_without_doi_searches_crossref_and_stores_verified_match(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <id>https://arxiv.org/abs/2501.00663</id><title>Learning to Memorize at Test Time</title>
        <summary>Abstract.</summary><published>2025-01-02T00:00:00Z</published>
        <author><name>Ali Behrouz</name></author><author><name>Peilin Zhong</name></author>
        </entry></feed>'''
        html = b"<html><main><h1>Learning to Memorize at Test Time</h1><p>Full paper text with methods, results and discussion.</p></main></html>"
        crossref = {"message": {"items": [{
            "title": ["Learning to Memorize at Test Time"], "DOI": "10.5555/titans.2025",
            "author": [{"family": "Behrouz"}, {"family": "Zhong"}],
            "published": {"date-parts": [[2025, 1, 2]]},
        }]}}
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            FetchResult("https://arxiv.org/html/2501.00663", 200, html, "text/html"),
            FetchResult("https://api.datacite.org/dois/10.48550%2FarXiv.2501.00663", 404, b"{}", "application/json"),
            FetchResult("https://api.crossref.org/works", 200, json.dumps(crossref).encode(), "application/json"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(arxiv_id="2501.00663")
        self.assertEqual(result["doi"], "10.5555/titans.2025")
        self.assertEqual(result["source_ids"]["doi"], "10.5555/titans.2025")
        self.assertEqual(result["representation_type"], "html")


    def test_arxiv_uses_verified_canonical_datacite_doi(self):
        atom = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Learning to Memorize at Test Time</title><summary>Abstract.</summary>
        <published>2025-01-02T00:00:00Z</published><author><name>Ali Behrouz</name></author>
        </entry></feed>'''
        html = b"<html><main><p>Complete article body for the canonical DOI regression test.</p></main></html>"
        datacite = {"data": {"attributes": {
            "doi": "10.48550/arXiv.2501.00663",
            "titles": [{"title": "Learning to Memorize at Test Time"}],
        }}}
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://export.arxiv.org/api/query", 200, atom, "application/atom+xml"),
            FetchResult("https://arxiv.org/html/2501.00663", 200, html, "text/html"),
            FetchResult("https://api.datacite.org/dois/10.48550%2FarXiv.2501.00663", 200,
                        json.dumps(datacite).encode(), "application/json"),
        ]
        progress = []
        result = PaperMetadataResolver(fetcher).resolve(arxiv_id="2501.00663", progress=progress.append)
        self.assertTrue(any("DataCite" in stage for stage in progress))
        self.assertTrue(any("completed" in stage for stage in progress))
        self.assertEqual(result["doi"], "10.48550/arXiv.2501.00663")
        self.assertEqual(result["doi_source"], "datacite_arxiv_record")
        self.assertEqual(result["source_ids"]["doi"], "10.48550/arXiv.2501.00663")
        self.assertEqual(fetcher.fetch.call_count, 3)


    def test_publisher_without_embedded_doi_uses_verified_crossref_title_match(self):
        landing = b'''<html><head><meta name="citation_title" content="A Distinctive Study of Reliable Graph Retrieval">
        <meta name="citation_author" content="Jane Doe"><meta name="citation_publication_date" content="2024-06-01"></head>
        <body><main><p>Publisher landing page with abstract and citation details. This page provides enough visible text to identify the work, but intentionally has no DOI metadata. The resolver should search a DOI registry using the title and authors.</p></main></body></html>'''
        crossref = {"message": {"items": [{
            "title": ["A Distinctive Study of Reliable Graph Retrieval"], "DOI": "10.7777/graph.2024",
            "author": [{"family": "Doe"}], "published": {"date-parts": [[2024, 6, 1]]},
        }]}}
        fetcher = Mock()
        fetcher.fetch.side_effect = [
            FetchResult("https://link.springer.com/article", 200, landing, "text/html"),
            FetchResult("https://api.crossref.org/works", 200, json.dumps(crossref).encode(), "application/json"),
        ]
        result = PaperMetadataResolver(fetcher).resolve(url="https://link.springer.com/article")
        self.assertEqual(result["doi"], "10.7777/graph.2024")
        self.assertEqual(result["doi_source"], "bibliographic_search")
        self.assertEqual(result["source_ids"]["doi"], "10.7777/graph.2024")

    def test_doi_search_uses_title_and_rejects_unrelated_crossref_results(self):
        unrelated = {"message": {"items": [{
            "title": ["A Completely Different Publication"], "DOI": "10.5555/wrong",
            "author": [{"family": "Someone"}], "published": {"date-parts": [[2025, 1, 1]]},
        }]}}
        fetcher = Mock()
        fetcher.fetch.return_value = FetchResult(
            "https://api.crossref.org/works", 200, json.dumps(unrelated).encode(), "application/json"
        )
        resolver = PaperMetadataResolver(fetcher)
        self.assertIsNone(resolver._discover_doi("A Very Specific Research Paper About Graph Retrieval", ["Jane Doe"], 2025))
        self.assertEqual(fetcher.fetch.call_count, 2)

    def test_unknown_non_pdf_url_is_rejected_as_unclassified(self):
        fetcher = Mock()
        with self.assertRaisesRegex(ValueError, "Cannot identify publication source"):
            PaperMetadataResolver(fetcher).resolve(url="https://unknown.example/random/path")
        fetcher.fetch.assert_not_called()

    def test_classifies_common_scholarly_sources(self):
        self.assertEqual(PaperMetadataResolver._source_type("https://doi.org/10.1234/abc"), "doi")
        self.assertEqual(PaperMetadataResolver._source_type("https://www.elibrary.ru/download/item.pdf"), "direct_pdf")
        self.assertEqual(PaperMetadataResolver._source_type("https://openreview.net/forum?id=abc"), "scholarly_landing_page")

    def test_fetch_failure_still_returns_a_registerable_url_record(self):
        fetcher = Mock()
        fetcher.fetch.side_effect = OSError("offline")
        result = PaperMetadataResolver(fetcher).resolve(url="https://example.org/papers/graph_paper.pdf")
        self.assertEqual(result["title"], "graph paper")
        self.assertIn("offline", result["fetch_error"])
        self.assertEqual(result["url"], "https://example.org/papers/graph_paper.pdf")

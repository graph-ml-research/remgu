import unittest

from remgu.knowledge.html_text_extractor import HTMLTextExtractor


class TestHTMLTextExtractor(unittest.TestCase):
    def test_extracts_article_text_and_skips_non_content(self):
        html = """<html><head><title>Paper</title><script>secret()</script></head>
        <body><nav>Navigation</nav><main><h1>Research title</h1>
        <p>Visible article text &amp; details.</p></main><footer>Footer</footer></body></html>"""
        text = HTMLTextExtractor().extract(html)
        self.assertIn("Research title", text)
        self.assertIn("Visible article text & details.", text)
        self.assertNotIn("Navigation", text)
        self.assertNotIn("Footer", text)
        self.assertNotIn("secret", text)

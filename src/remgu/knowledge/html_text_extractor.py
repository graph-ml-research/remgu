"""Extract readable article text from HTML without optional dependencies."""

from __future__ import annotations

from html.parser import HTMLParser
import re


class HTMLTextExtractor(HTMLParser):
    """Collect visible text while skipping non-content and navigation elements."""

    _IGNORED = {"script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form"}
    _BLOCKS = {"address", "article", "blockquote", "br", "dd", "div", "dl", "dt", "h1", "h2", "h3",
               "h4", "h5", "h6", "li", "main", "p", "section", "table", "tr"}

    def __init__(self) -> None:
        """Init.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Handle starttag.
        
        Args:
            tag: tag value used by this operation.
            attrs: attrs value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if tag in self._IGNORED:
            self._ignored_depth += 1
        elif not self._ignored_depth and tag in self._BLOCKS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        """Handle endtag.
        
        Args:
            tag: tag value used by this operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if tag in self._IGNORED and self._ignored_depth:
            self._ignored_depth -= 1
        elif not self._ignored_depth and tag in self._BLOCKS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        """Handle data.
        
        Args:
            data: Input data used by the operation.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        if not self._ignored_depth and data.strip():
            self._parts.append(data)

    def extract(self, document: str) -> str:
        """Extract.
        
        Args:
            document: document value used by this operation.
        
        Returns:
            str: The str produced by this operation: extract.
        """
        self.feed(document)
        self.close()
        lines = [re.sub(r"\s+", " ", part).strip() for part in self._parts]
        return "\n".join(line for line in lines if line)

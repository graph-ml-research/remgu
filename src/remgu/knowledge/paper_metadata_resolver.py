"""Resolve bibliographic metadata from identifiers and arbitrary publication URLs."""

from __future__ import annotations

from datetime import datetime
from html import unescape
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import quote, unquote, urljoin, urlparse
import importlib.util
import json
import re
import xml.etree.ElementTree as ET

from remgu.knowledge.safe_url_fetcher import SafeURLFetcher
from remgu.knowledge.html_text_extractor import HTMLTextExtractor



class PaperMetadataResolver:
    """Fetch and normalize metadata for DOI, arXiv, publisher and direct-PDF URLs."""

    @staticmethod
    def _clean(value: str | None) -> str:
        """Clean.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str: The str produced by this operation: clean.
        """
        return re.sub(r"\s+", " ", unescape(value or "")).strip()

    @staticmethod
    def _meta_values(document: str) -> dict[str, list[str]]:
        """Meta values.
        
        Args:
            document: document value used by this operation.
        
        Returns:
            dict[str, list[str]]: The dict[str, list[str]] produced by this operation: meta values.
        """
        values: dict[str, list[str]] = {}
        for tag in re.findall(r"<meta\b[^>]*>", document, flags=re.IGNORECASE):
            attrs = {key.lower(): PaperMetadataResolver._clean(value) for key, _, value in re.findall(
                r"([\w:-]+)\s*=\s*(['\"])(.*?)\2", tag, flags=re.IGNORECASE | re.DOTALL
            )}
            key = attrs.get("name") or attrs.get("property") or attrs.get("itemprop")
            value = attrs.get("content")
            if key and value:
                values.setdefault(key.casefold(), []).append(value)
        return values

    @staticmethod
    def _first(values: dict[str, list[str]], *keys: str) -> str | None:
        """First.
        
        Args:
            values: values value used by this operation.
            *keys: *keys value used by this operation.
        
        Returns:
            str | None: The str | None produced by this operation: first.
        """
        for key in keys:
            found = values.get(key.casefold())
            if found:
                return found[0]
        return None

    @staticmethod
    def _year(value: str | None) -> int | None:
        """Year.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            int | None: The int | None produced by this operation: year.
        """
        match = re.search(r"\b(19|20)\d{2}\b", value or "")
        return int(match.group(0)) if match else None

    @staticmethod
    def _arxiv_id(value: str) -> str | None:
        """Arxiv id.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str | None: The str | None produced by this operation: arxiv id.
        """
        pattern = r"(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+/\d{7}(?:v\d+)?)"
        match = re.fullmatch(pattern, value.strip(), re.I) or re.search(r"(?:arxiv\s*:\s*|arxiv\.org/(?:abs|pdf)/)" + pattern, value, re.I)
        return match.group(1) if match else None

    @staticmethod
    def _doi(value: str) -> str | None:
        """Doi.
        
        Args:
            value: value value used by this operation.
        
        Returns:
            str | None: The str | None produced by this operation: doi.
        """
        match = re.search(r"10\.\d{4,9}/[^\s<>\"'?#]+", value, re.I)
        return unquote(match.group(0)).rstrip(".,);]") if match else None

    @staticmethod
    def _pdf_metadata(content: bytes) -> dict[str, Any]:
        """Pdf metadata.
        
        Args:
            content: Content supplied to the operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: pdf metadata.
        """
        if importlib.util.find_spec("pypdf") is None:
            return {}
        try:
            from pypdf import PdfReader
            reader = PdfReader(BytesIO(content))
            metadata = reader.metadata
            result: dict[str, Any] = {}
            if metadata:
                title = PaperMetadataResolver._clean(getattr(metadata, "title", None))
                author = PaperMetadataResolver._clean(getattr(metadata, "author", None))
                if title:
                    result["title"] = title
                if author:
                    result["authors"] = [part.strip() for part in re.split(r"[,;]", author) if part.strip()]
            if reader.pages:
                extracted = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
                if extracted:
                    result["text"] = extracted[:250000]
                    if not result.get("title"):
                        first_lines = [line.strip() for line in extracted.splitlines() if line.strip()]
                        if first_lines:
                            result["title"] = first_lines[0][:300]
            return result
        except Exception:
            return {}

    def __init__(self, fetcher: Any | None = None) -> None:
        """Init.
        
        Args:
            fetcher: HTTP fetcher used to retrieve remote resources. Optional; defaults to the configured value.
        
        Returns:
            None: No value is returned; the method performs the operation described above.
        """
        self.fetcher = fetcher or SafeURLFetcher(timeout=12.0, max_bytes=20_000_000, max_redirects=4)

    def _fetch_json(self, url: str) -> dict[str, Any] | None:
        """Fetch json.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            dict[str, Any] | None: The dict[str, Any] | None produced by this operation: fetch json.
        """
        try:
            response = self.fetcher.fetch(url)
            return json.loads(response.content.decode("utf-8"))
        except Exception:
            return None

    def _resolve_doi(self, doi: str) -> dict[str, Any]:
        """Resolve doi.
        
        Args:
            doi: doi value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: resolve doi.
        """
        normalized = doi.strip().removeprefix("https://doi.org/").removeprefix("http://doi.org/")
        payload = self._fetch_json(f"https://api.crossref.org/works/{quote(normalized, safe='')}")
        message = payload.get("message", {}) if payload else {}
        if not message:
            payload = self._fetch_json(f"https://api.datacite.org/dois/{quote(normalized, safe='')}")
            attributes = ((payload or {}).get("data") or {}).get("attributes", {})
            titles = attributes.get("titles", [])
            creators = attributes.get("creators", [])
            resolved = {
                "title": self._clean(titles[0].get("title")) if titles else None,
                "authors": [x.get("name") or " ".join(filter(None, [x.get("givenName"), x.get("familyName")])) for x in creators],
                "year": self._year(str(attributes.get("publicationYear") or "")),
                "doi": normalized, "source_ids": {"doi": normalized},
                "abstract": attributes.get("descriptions", [{}])[0].get("description") if attributes.get("descriptions") else None,
            }
            if not resolved["title"]:
                resolved["fetch_error"] = "Crossref and DataCite did not return bibliographic metadata"
            return resolved
        date_parts = message.get("published", {}).get("date-parts") or message.get("created", {}).get("date-parts") or []
        authors = [" ".join(filter(None, [x.get("given"), x.get("family")])) for x in message.get("author", [])]
        return {
            "title": self._clean((message.get("title") or [None])[0]),
            "authors": [x for x in authors if x],
            "year": date_parts[0][0] if date_parts and date_parts[0] else None,
            "doi": normalized, "source_ids": {"doi": normalized},
            "abstract": self._clean(message.get("abstract")),
            "journal": self._clean((message.get("container-title") or [None])[0]),
        }

    @staticmethod
    def _html_content(response: Any) -> tuple[str, dict[str, Any], list[dict[str, str]]]:
        """Html content.
        
        Args:
            response: Response returned by the provider.
        
        Returns:
            tuple[str, dict[str, Any], list[dict[str, str]]]: The tuple[str, dict[str, Any], list[dict[str, str]]] produced by this operation: html content.
        """
        document = response.content.decode("utf-8", errors="replace")
        metadata = PaperMetadataResolver._meta_values(document)
        title = PaperMetadataResolver._first(metadata, "citation_title", "dc.title", "dcterms.title", "og:title", "twitter:title")
        if not title:
            title_match = re.search(r"<title\b[^>]*>(.*?)</title>", document, re.I | re.S)
            title = PaperMetadataResolver._clean(re.sub(r"<[^>]+>", " ", title_match.group(1))) if title_match else None
        authors = metadata.get("citation_author") or metadata.get("author") or metadata.get("dc.creator") or []
        date = PaperMetadataResolver._first(metadata, "citation_publication_date", "citation_date", "dc.date", "article:published_time", "date")
        abstract = PaperMetadataResolver._first(metadata, "citation_abstract", "dc.description", "description", "og:description")
        doi = PaperMetadataResolver._doi(" ".join(metadata.get("citation_doi", []) + metadata.get("dc.identifier", [])))
        candidates: list[dict[str, str]] = []
        for key, kind in (("citation_fulltext_html_url", "html"), ("citation_pdf_url", "pdf")):
            for candidate in metadata.get(key, []):
                scheme = urlparse(candidate).scheme
                if not scheme or scheme in {"http", "https"}:
                    candidates.append({"url": candidate, "type": kind})
        text = HTMLTextExtractor().extract(document)
        return text, {"title": title, "authors": authors, "year": PaperMetadataResolver._year(date),
                      "doi": doi, "abstract": abstract}, candidates

    def _fetch_representation(self, url: str, kind: str) -> dict[str, Any]:
        """Fetch representation.
        
        Args:
            url: URL of the remote resource.
            kind: kind value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: fetch representation.
        """
        response = self.fetcher.fetch(url)
        final_url = response.url or url
        if kind == "pdf" or "application/pdf" in (response.content_type or "").lower() or response.content.startswith(b"%PDF-"):
            extracted = self._pdf_metadata(response.content)
            extracted.update({"representation_type": "pdf", "text_source_url": final_url})
            return extracted
        document = response.content.decode("utf-8", errors="replace")
        text = HTMLTextExtractor().extract(document)
        return {"text": text[:250000] if text else None, "representation_type": "html",
                "text_source_url": final_url}

    def _resolve_arxiv(self, arxiv_id: str) -> dict[str, Any]:
        """Resolve arxiv.
        
        Args:
            arxiv_id: arxiv id value used by this operation.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: resolve arxiv.
        """
        api_url = f"https://export.arxiv.org/api/query?id_list={quote(arxiv_id, safe='./')}"
        response = self.fetcher.fetch(api_url)
        root = ET.fromstring(response.content)
        ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            raise ValueError(f"arXiv returned no record for {arxiv_id}")
        authors = [self._clean(node.findtext("a:name", default="", namespaces=ns)) for node in entry.findall("a:author", ns)]
        doi = self._clean(entry.findtext("x:doi", default="", namespaces=ns)) or None
        result: dict[str, Any] = {
            "title": self._clean(entry.findtext("a:title", default="", namespaces=ns)),
            "authors": [x for x in authors if x],
            "year": self._year(entry.findtext("a:published", default="", namespaces=ns)),
            "doi": doi, "abstract": self._clean(entry.findtext("a:summary", default="", namespaces=ns)),
            "source_ids": {"arxiv": arxiv_id, **({"doi": doi} if doi else {})},
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        }
        html_url = f"https://arxiv.org/html/{arxiv_id}"
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"
        errors = []
        try:
            html_data = self._fetch_representation(html_url, "html")
            if html_data.get("text"):
                result.update(html_data)
                result["representation_type"] = "html"
                result["additional_representations"] = [{"url": pdf_url, "type": "pdf"}]
                return result
            errors.append("arXiv HTML contained no extractable article text")
        except Exception as exc:
            errors.append(f"arXiv HTML: {type(exc).__name__}: {exc}")
        try:
            pdf_data = self._fetch_representation(pdf_url, "pdf")
            result.update({k: v for k, v in pdf_data.items() if v not in (None, "")})
            result["representation_type"] = "pdf"
            result["additional_representations"] = [{"url": html_url, "type": "html"}]
        except Exception as exc:
            errors.append(f"arXiv PDF: {type(exc).__name__}: {exc}")
        if not result.get("text"):
            result["fetch_error"] = "; ".join(errors) or "No full-text representation was available"
        return result

    def _resolve_url(self, url: str) -> dict[str, Any]:
        """Resolve url.
        
        Args:
            url: URL of the remote resource.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: resolve url.
        """
        response = self.fetcher.fetch(url)
        content_type = (response.content_type or "").lower()
        final_url = response.url or url
        result: dict[str, Any] = {"url": url, "final_url": final_url}
        is_pdf = "application/pdf" in content_type or final_url.lower().split("?", 1)[0].endswith(".pdf") or response.content.startswith(b"%PDF-")
        if is_pdf:
            result.update(self._pdf_metadata(response.content))
            result.update({"representation_type": "pdf", "text_source_url": final_url})
            return result
        text, metadata, candidates = self._html_content(response)
        result.update(metadata)
        if not result.get("doi"):
            result["doi"] = self._doi(final_url)
        result["representation_type"] = "html"
        result["additional_representations"] = []
        result["text"] = text[:250000] if text else None
        result["text_source_url"] = final_url if text else None
        # Prefer an explicit full-text HTML endpoint, then use a publisher PDF as fallback.
        for candidate in candidates:
            candidate_url = urljoin(final_url, candidate["url"])
            if candidate_url == final_url:
                continue
            result["additional_representations"].append({"url": candidate_url, "type": candidate["type"]})
        if len(result.get("text") or "") < 200:
            preferred = sorted(candidates, key=lambda item: 0 if item["type"] == "html" else 1)
            for candidate in preferred:
                candidate_url = urljoin(final_url, candidate["url"])
                try:
                    extracted = self._fetch_representation(candidate_url, candidate["type"])
                    if extracted.get("text"):
                        result.update(extracted)
                        break
                except Exception as exc:
                    result.setdefault("representation_errors", []).append(
                        f"{candidate_url}: {type(exc).__name__}: {exc}")
        if result.get("doi"):
            result["source_ids"] = {"doi": result["doi"]}
        return result

    def resolve(self, *, title: str | None = None, doi: str | None = None,
                arxiv_id: str | None = None, url: str | None = None,
                authors: list[str] | None = None, year: int | None = None,
                text: str | None = None) -> dict[str, Any]:
        """Resolve what is available; preserve the submitted URL even on metadata failure.
        
        Args:
            title: title value used by this operation.
            doi: doi value used by this operation.
            arxiv_id: arxiv id value used by this operation.
            url: URL of the remote resource.
            authors: authors value used by this operation.
            year: year value used by this operation.
            text: Text content to process.
        
        Returns:
            dict[str, Any]: The dict[str, Any] produced by this operation: resolve what is available; preserve the submitted URL even on metadata failure.
        """
        source_url = url
        inferred_arxiv = self._arxiv_id(arxiv_id or url or "")
        inferred_doi = self._doi(doi or url or "")
        metadata: dict[str, Any] = {}
        if inferred_arxiv:
            try:
                metadata = self._resolve_arxiv(inferred_arxiv)
                source_url = metadata.get("url") or source_url
            except Exception as exc:
                metadata = {"source_ids": {"arxiv": inferred_arxiv},
                            "url": source_url or f"https://arxiv.org/abs/{inferred_arxiv}",
                            "fetch_error": f"{type(exc).__name__}: {exc}"}
                source_url = metadata["url"]
        elif inferred_doi and (not url or urlparse(url).hostname in {"doi.org", "www.doi.org", "dx.doi.org"}):
            metadata = self._resolve_doi(inferred_doi)
            doi_url = f"https://doi.org/{inferred_doi}"
            source_url = source_url or doi_url
            try:
                landing = self._resolve_url(doi_url)
                metadata = {**landing, **{key: value for key, value in metadata.items()
                                          if value not in (None, [], "")}}
                metadata["source_ids"] = {**landing.get("source_ids", {}),
                                          **metadata.get("source_ids", {}), "doi": inferred_doi}
            except Exception as exc:
                metadata.setdefault("representation_errors", []).append(
                    f"{doi_url}: {type(exc).__name__}: {exc}")
        elif url:
            try:
                metadata = self._resolve_url(url)
            except Exception as exc:
                metadata = {"fetch_error": f"{type(exc).__name__}: {exc}"}
        if url and not metadata.get("title") and not inferred_arxiv:
            # A DOI discovered in publisher-page metadata is often richer than page tags.
            discovered_doi = metadata.get("doi")
            if discovered_doi:
                enriched = self._resolve_doi(discovered_doi)
                metadata = {**metadata, **{k: v for k, v in enriched.items() if v not in (None, [], "")}}
        if text and not metadata.get("text"):
            metadata["text"] = text
        resolved_title = title or metadata.get("title")
        if not resolved_title and source_url:
            name = unquote(PurePosixPath(urlparse(source_url).path).name)
            resolved_title = re.sub(r"[_-]+", " ", re.sub(r"\.[A-Za-z0-9]{1,8}$", "", name)).strip() or source_url
        if not resolved_title:
            resolved_title = inferred_doi or inferred_arxiv or "Untitled publication"
        resolved_authors = authors if authors else metadata.get("authors", [])
        if not title and not metadata.get("title") and (url or doi or arxiv_id) and not metadata.get("fetch_error"):
            metadata["fetch_error"] = "No bibliographic metadata was returned by the source"
        source_ids = dict(metadata.get("source_ids") or {})
        if inferred_arxiv:
            source_ids["arxiv"] = inferred_arxiv
        if inferred_doi or metadata.get("doi"):
            source_ids["doi"] = inferred_doi or metadata["doi"]
        representation_type = metadata.get("representation_type", "url")
        if source_url and urlparse(source_url).path.lower().endswith(".pdf"):
            representation_type = "pdf"
        return {
            "title": self._clean(resolved_title), "authors": resolved_authors or [],
            "year": year or metadata.get("year"), "doi": inferred_doi or metadata.get("doi"),
            "url": source_url, "text": metadata.get("text") or text,
            "abstract": metadata.get("abstract"), "journal": metadata.get("journal"),
            "source_ids": source_ids, "representation_type": representation_type,
            "additional_representations": metadata.get("additional_representations", []),
            "text_source_url": metadata.get("text_source_url"),
            "representation_errors": metadata.get("representation_errors", []),
            "fetch_error": metadata.get("fetch_error"),
        }

"""Resolve bibliographic metadata from identifiers and arbitrary publication URLs."""

from __future__ import annotations

from difflib import SequenceMatcher
from html import unescape
from io import BytesIO
from pathlib import PurePosixPath
from typing import Any, Callable
from urllib.parse import quote, quote_plus, unquote, urljoin, urlparse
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
        normalized = value.strip()
        normalized = re.sub(r"\.pdf(?:[?#].*)?$", "", normalized, flags=re.IGNORECASE)
        match = re.fullmatch(pattern, normalized, re.I) or re.search(
            r"(?:arxiv\s*:\s*|(?:arxiv\.org|ar5iv\.labs\.arxiv\.org)/(?:abs|pdf|html|e-print)/)" + pattern,
            normalized, re.I,
        )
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
    def _source_type(url: str) -> str | None:
        """Identify a supported publication URL from its host and path.

        Args:
            url: Candidate publication URL.

        Returns:
            str | None: Recognized source type, or None when the URL is unsupported.
        """
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        host = parsed.hostname.lower().removeprefix("www.")
        if host in {"arxiv.org", "export.arxiv.org", "ar5iv.labs.arxiv.org"} and re.search(
            r"^/(?:abs|pdf|html|e-print)/", parsed.path, re.IGNORECASE
        ):
            return "arxiv"
        if host in {"doi.org", "dx.doi.org", "www.doi.org"}:
            return "doi"
        if parsed.path.lower().endswith(".pdf"):
            return "direct_pdf"
        scholarly_hosts = (
            "biorxiv.org", "medrxiv.org", "pubmed.ncbi.nlm.nih.gov", "europepmc.org",
            "pmc.ncbi.nlm.nih.gov", "openreview.net", "aclanthology.org",
            "proceedings.mlr.press", "dl.acm.org", "ieeexplore.ieee.org",
            "link.springer.com", "sciencedirect.com", "nature.com", "journals.plos.org",
            "frontiersin.org", "onlinelibrary.wiley.com", "tandfonline.com",
            "academic.oup.com", "journals.sagepub.com", "cambridge.org", "degruyter.com",
            "royalsocietypublishing.org", "aps.org", "journals.aps.org", "iopscience.iop.org",
            "mdpi.com", "jstor.org", "projecteuclid.org", "cyberleninka.ru",
            "hal.science", "hal.archives-ouvertes.fr", "osf.io", "zenodo.org",
            "figshare.com", "dataverse.harvard.edu", "researchsquare.com", "ssrn.com",
            "semanticscholar.org", "core.ac.uk", "elibrary.ru", "researchgate.net",
        )
        if any(host == domain or host.endswith("." + domain) for domain in scholarly_hosts):
            return "scholarly_landing_page"
        return None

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

    @staticmethod
    def _report_progress(progress: Callable[[str], None] | None, message: str) -> None:
        """Send one processing-stage message when a progress callback is supplied.

        Args:
            progress: Optional callback receiving human-readable progress messages.
            message: Processing-stage message.

        Returns:
            None: No value is returned; the message is forwarded to the callback.
        """
        if progress is not None:
            progress(message)

    @staticmethod
    def _title_similarity(first: str, second: str) -> float:
        """Compare bibliographic titles after removing punctuation and case differences.

        Args:
            first: First publication title.
            second: Second publication title.

        Returns:
            float: Similarity score between zero and one.
        """
        left = re.sub(r"[^a-z0-9]+", " ", first.casefold()).strip()
        right = re.sub(r"[^a-z0-9]+", " ", second.casefold()).strip()
        if not left or not right:
            return 0.0
        sequence_score = SequenceMatcher(None, left, right).ratio()
        left_words = set(left.split())
        right_words = set(right.split())
        overlap_score = len(left_words & right_words) / max(len(left_words), len(right_words))
        return max(sequence_score, overlap_score)

    @staticmethod
    def _author_overlap(first: list[str], second: list[dict[str, Any]]) -> float:
        """Measure overlap between source authors and a bibliographic candidate.

        Args:
            first: Authors extracted from the source publication.
            second: Author records returned by a DOI registry.

        Returns:
            float: Fraction of source-author surnames found in the candidate.
        """
        source_names = {re.sub(r"[^a-z]", "", name.casefold().split()[-1])
                        for name in first if name.split()}
        candidate_names = {re.sub(r"[^a-z]", "", str(author.get("family", "")).casefold())
                           for author in second if author.get("family")}
        if not source_names or not candidate_names:
            return 1.0
        return len(source_names & candidate_names) / len(source_names)

    def _discover_arxiv_doi(self, arxiv_id: str, title: str | None) -> str | None:
        """Verify the canonical DataCite DOI assigned to an arXiv record.

        Args:
            arxiv_id: arXiv identifier without a URL prefix.
            title: Title returned by the arXiv metadata API.

        Returns:
            str | None: Verified arXiv DOI, or None when DataCite has no matching record.
        """
        candidate_doi = f"10.48550/arXiv.{arxiv_id}"
        payload = self._fetch_json(
            f"https://api.datacite.org/dois/{quote(candidate_doi, safe='')}"
        )
        attributes = ((payload or {}).get("data") or {}).get("attributes", {})
        registered_doi = self._clean(attributes.get("doi")) or None
        titles = attributes.get("titles") or []
        registered_title = self._clean(titles[0].get("title")) if titles else ""
        if registered_doi and registered_title and self._title_similarity(title or "", registered_title) >= 0.92:
            return registered_doi
        return None

    def _discover_doi(self, title: str | None, authors: list[str] | None = None,
                      year: int | None = None) -> str | None:
        """Find a DOI by bibliographic search and reject weak title or author matches.

        Args:
            title: Publication title to search for.
            authors: Known publication authors, when available.
            year: Known publication year, when available.

        Returns:
            str | None: DOI of a sufficiently close bibliographic match, otherwise None.
        """
        if not title or len(title.strip()) < 12:
            return None
        query = quote_plus(" ".join([title, *(authors or [])[:3]]))
        crossref = self._fetch_json(
            f"https://api.crossref.org/works?query.bibliographic={query}&rows=5"
        )
        candidates = ((crossref or {}).get("message") or {}).get("items", [])
        for candidate in candidates:
            candidate_title = self._clean((candidate.get("title") or [None])[0])
            similarity = self._title_similarity(title, candidate_title)
            candidate_authors = candidate.get("author") or []
            author_overlap = self._author_overlap(authors or [], candidate_authors)
            candidate_year = self._year(str((candidate.get("published") or {}).get("date-parts") or ""))
            year_matches = year is None or candidate_year is None or abs(year - candidate_year) <= 2
            authors_match = not authors or not candidate_authors or author_overlap >= 0.5
            doi = self._clean(candidate.get("DOI")) or None
            if doi and similarity >= 0.92 and year_matches and authors_match:
                return doi
        openalex = self._fetch_json(
            f"https://api.openalex.org/works?search={quote_plus(title)}&per-page=5"
        )
        for candidate in (openalex or {}).get("results", []):
            candidate_title = self._clean(candidate.get("title"))
            similarity = self._title_similarity(title, candidate_title)
            candidate_year = candidate.get("publication_year")
            year_matches = year is None or candidate_year is None or abs(year - int(candidate_year)) <= 2
            candidate_authors = [
                {"family": str((authorship.get("author") or {}).get("display_name", "")).split()[-1]}
                for authorship in candidate.get("authorships", [])
                if (authorship.get("author") or {}).get("display_name")
            ]
            authors_match = not authors or not candidate_authors or self._author_overlap(authors, candidate_authors) >= 0.5
            doi = self._doi(str(candidate.get("doi") or ""))
            if doi and similarity >= 0.92 and year_matches and authors_match:
                return doi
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

    def _resolve_arxiv(self, arxiv_id: str,
                       progress: Callable[[str], None] | None = None) -> dict[str, Any]:
        """Resolve arXiv metadata and retrieve HTML first with a PDF fallback.

        Args:
            arxiv_id: arXiv identifier to resolve.
            progress: Optional callback receiving processing-stage messages.

        Returns:
            dict[str, Any]: Bibliographic metadata and the best available full-text representation.
        """
        self._report_progress(progress, f"[1/5] Requesting arXiv metadata for {arxiv_id}...")
        api_url = f"https://export.arxiv.org/api/query?id_list={quote(arxiv_id, safe='./')}"
        response = self.fetcher.fetch(api_url)
        root = ET.fromstring(response.content)
        ns = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            raise ValueError(f"arXiv returned no record for {arxiv_id}")
        authors = [self._clean(node.findtext("a:name", default="", namespaces=ns)) for node in entry.findall("a:author", ns)]
        doi = self._clean(entry.findtext("x:doi", default="", namespaces=ns)) or None
        if not doi:
            for link in entry.findall("a:link", ns):
                if (link.get("title") or "").casefold() == "doi" or "doi.org/" in (link.get("href") or ""):
                    doi = self._doi(link.get("href", ""))
                    if doi:
                        break
        result: dict[str, Any] = {
            "title": self._clean(entry.findtext("a:title", default="", namespaces=ns)),
            "authors": [x for x in authors if x],
            "year": self._year(entry.findtext("a:published", default="", namespaces=ns)),
            "doi": doi, "abstract": self._clean(entry.findtext("a:summary", default="", namespaces=ns)),
            "source_ids": {"arxiv": arxiv_id, **({"doi": doi} if doi else {})},
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        }
        journal_ref = self._clean(entry.findtext("x:journal_ref", default="", namespaces=ns)) or None
        if journal_ref:
            result["journal"] = journal_ref
        html_url = f"https://arxiv.org/html/{arxiv_id}"
        pdf_url = f"https://arxiv.org/pdf/{arxiv_id}"
        errors = []
        self._report_progress(progress, "[2/5] Retrieving the article's HTML full text...")
        try:
            html_data = self._fetch_representation(html_url, "html")
            if html_data.get("text"):
                result.update(html_data)
                self._report_progress(progress, "[3/5] HTML article text extracted; PDF retained as an alternate representation.")
                result["representation_type"] = "html"
                result["additional_representations"] = [{"url": pdf_url, "type": "pdf"}]
                return result
            errors.append("arXiv HTML contained no extractable article text")
        except Exception as exc:
            errors.append(f"arXiv HTML: {type(exc).__name__}: {exc}")
        self._report_progress(progress, "[3/5] HTML is unavailable; trying the PDF representation...")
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

    def _resolve_url(self, url: str,
                     progress: Callable[[str], None] | None = None) -> dict[str, Any]:
        """Resolve publisher or repository metadata and extract its best representation.

        Args:
            url: URL of the remote resource.
            progress: Optional callback receiving processing-stage messages.

        Returns:
            dict[str, Any]: Bibliographic metadata and extracted full text when available.
        """
        self._report_progress(progress, "[1/5] Downloading the publication landing page or PDF...")
        response = self.fetcher.fetch(url)
        content_type = (response.content_type or "").lower()
        final_url = response.url or url
        result: dict[str, Any] = {"url": url, "final_url": final_url}
        is_pdf = "application/pdf" in content_type or final_url.lower().split("?", 1)[0].endswith(".pdf") or response.content.startswith(b"%PDF-")
        if is_pdf:
            self._report_progress(progress, "[2/5] Extracting PDF metadata and text...")
            result.update(self._pdf_metadata(response.content))
            result.update({"representation_type": "pdf", "text_source_url": final_url})
            return result
        self._report_progress(progress, "[2/5] Extracting HTML metadata and text...")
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
                text: str | None = None,
                progress: Callable[[str], None] | None = None) -> dict[str, Any]:
        """Resolve what is available; preserve the submitted URL even on metadata failure.
        
        Args:
            title: title value used by this operation.
            doi: doi value used by this operation.
            arxiv_id: arxiv id value used by this operation.
            url: URL of the remote resource.
            authors: authors value used by this operation.
            year: year value used by this operation.
            text: Text content to process.
            progress: Optional callback receiving human-readable processing stages.
        
        Returns:
            dict[str, Any]: Resolved metadata, source identifiers, and extracted article text.
        """
        source_url = url
        self._report_progress(progress, "[0/5] Identifying the publication source...")
        inferred_arxiv = self._arxiv_id(arxiv_id or url or "")
        inferred_doi = self._doi(doi or url or "")
        detected_source_type = "arxiv" if inferred_arxiv else (
            "doi" if inferred_doi and (not url or not urlparse(url).hostname or urlparse(url).hostname in {"doi.org", "www.doi.org", "dx.doi.org"})
            else self._source_type(url) if url else None
        )
        metadata: dict[str, Any] = {}
        if url and not detected_source_type and not inferred_arxiv:
            raise ValueError(
                f"Cannot identify publication source from URL: {url}. "
                "Supported sources include arXiv, DOI links, direct PDF URLs, "
                "and recognized scholarly repositories/publishers."
            )
        if inferred_arxiv:
            try:
                metadata = self._resolve_arxiv(inferred_arxiv, progress)
                source_url = metadata.get("url") or source_url
            except Exception as exc:
                metadata = {"source_ids": {"arxiv": inferred_arxiv},
                            "url": source_url or f"https://arxiv.org/abs/{inferred_arxiv}",
                            "fetch_error": f"{type(exc).__name__}: {exc}"}
                source_url = metadata["url"]
        elif inferred_doi and (not url or not urlparse(url).hostname or urlparse(url).hostname in {"doi.org", "www.doi.org", "dx.doi.org"}):
            self._report_progress(progress, "[1/5] Resolving DOI metadata...")
            metadata = self._resolve_doi(inferred_doi)
            doi_url = f"https://doi.org/{inferred_doi}"
            if not url or not urlparse(url).hostname:
                source_url = doi_url
            else:
                source_url = source_url or doi_url
            try:
                landing = self._resolve_url(doi_url, progress)
                metadata = {**landing, **{key: value for key, value in metadata.items()
                                          if value not in (None, [], "")}}
                metadata["source_ids"] = {**landing.get("source_ids", {}),
                                          **metadata.get("source_ids", {}), "doi": inferred_doi}
            except Exception as exc:
                metadata.setdefault("representation_errors", []).append(
                    f"{doi_url}: {type(exc).__name__}: {exc}")
        elif url:
            try:
                metadata = self._resolve_url(url, progress)
            except Exception as exc:
                metadata = {"fetch_error": f"{type(exc).__name__}: {exc}"}
        if url and not metadata.get("title") and not inferred_arxiv:
            # A DOI discovered in publisher-page metadata is often richer than page tags.
            discovered_doi = metadata.get("doi")
            if discovered_doi:
                enriched = self._resolve_doi(discovered_doi)
                metadata = {**metadata, **{k: v for k, v in enriched.items() if v not in (None, [], "")}}
        doi_source = "source_metadata" if metadata.get("doi") else None
        if not inferred_arxiv:
            self._report_progress(progress, "[3/5] Bibliographic fields parsed from the source.")
        if not metadata.get("doi"):
            embedded_doi = self._doi(" ".join((url or "", metadata.get("final_url", ""), metadata.get("text", ""))))
            if embedded_doi:
                metadata["doi"] = embedded_doi
                doi_source = "embedded_source_text_or_url"
        if not metadata.get("doi") and inferred_arxiv:
            self._report_progress(progress, "[4/5] Checking the canonical arXiv DOI in DataCite...")
            discovered_doi = self._discover_arxiv_doi(inferred_arxiv, title or metadata.get("title"))
            if discovered_doi:
                metadata["doi"] = discovered_doi
                doi_source = "datacite_arxiv_record"
        if not metadata.get("doi"):
            self._report_progress(progress, "[4/5] DOI is absent in source metadata; searching Crossref and OpenAlex...")
            discovered_doi = self._discover_doi(
                title or metadata.get("title"), authors or metadata.get("authors"), year or metadata.get("year")
            )
            if discovered_doi:
                metadata["doi"] = discovered_doi
                doi_source = "bibliographic_search"
                self._report_progress(progress, f"[4/5] Found a bibliographically verified DOI: {discovered_doi}")
            else:
                self._report_progress(progress, "[4/5] No sufficiently reliable DOI match was found.")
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
        self._report_progress(progress, "[5/5] Bibliographic metadata and article text processing completed.")
        return {
            "title": self._clean(resolved_title), "authors": resolved_authors or [],
            "year": year or metadata.get("year"), "doi": inferred_doi or metadata.get("doi"),
            "url": source_url, "text": metadata.get("text") or text,
            "abstract": metadata.get("abstract"), "journal": metadata.get("journal"),
            "source_ids": source_ids, "source_type": detected_source_type,
            "doi_source": doi_source, "representation_type": representation_type,
            "additional_representations": metadata.get("additional_representations", []),
            "text_source_url": metadata.get("text_source_url"),
            "representation_errors": metadata.get("representation_errors", []),
            "fetch_error": metadata.get("fetch_error"),
        }

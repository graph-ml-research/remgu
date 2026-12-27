# Research Discovery: a student guide

Research Discovery helps you collect research materials, find related publications, and turn a discussion into an editable, evidence-aware draft. It stores records under `.research/discovery/`; it does not change your experiment runs.

## Choose a task

| I want to… | CLI | Python API | What I get |
|---|---|---|---|
| Save a paper, note, or discussion | `research discovery add` | `ResearchMaterialManager.register()` | A YAML record with an ID and source information |
| Find papers on a topic | `research discovery search-papers` | `PublicationSearch.search()` | A saved search session with merged provider results |
| Import a bibliography | `research discovery import-bibliography` | `BibliographyImporter.parse()` | Normalized BibTeX/RIS/CSV candidate records |
| Attach a PDF or URL | `research discovery attach` | `ResearchMaterialManager.add_representation()` | A representation linked to a material |
| Prepare a response to a discussion | `research draft reply` | `DraftReplyService.create()` | Markdown draft and YAML metadata; nothing is sent |

## 1. Save research materials

**Why:** keep papers, seminar notes, and discussions in one searchable research workspace. Registering a material creates a stable ID that later commands can refer to.

```bash
research discovery add discussion \
  --title "Lab meeting: graph retrieval" \
  --id graph-retrieval-meeting \
  --text "We discussed whether graph context improves retrieval." \
  --visibility private

# By DOI: title, authors, year and abstract are resolved via Crossref/DataCite
research discovery add paper --doi "10.1234/example"

# By URL or identifier: the source type is detected automatically
research add https://arxiv.org/html/2501.00663
research add https://arxiv.org/pdf/2501.00663
research add 2501.00663

# The longer compatibility syntax and explicit provider flags remain available
research discovery add paper --arxiv 2501.00663
research discovery add paper --url "https://arxiv.org/abs/2501.00663"

# Publisher landing pages or direct PDF URLs (including eLIBRARY)
research discovery add paper --url "https://www.elibrary.ru/download/elibrary_30469378_36682717.pdf"

# Manual entry remains available without external APIs
research discovery add paper --title "Graph retrieval for scientific literature" --year 2024 --author "Jane Doe"

research discovery list
research discovery attach graph-retrieval-meeting ./meeting-notes.pdf --type pdf
```

**Result:** records appear in `.research/discovery/materials/`. A material can have multiple representations, such as a PDF and a URL. Visibility defaults to `private`; change it only when you are allowed to share the material.

Python equivalent:

```python
from remgu import ResearchMaterialManager

materials = ResearchMaterialManager(".research")
meeting = materials.register(
    "discussion",
    "Lab meeting: graph retrieval",
    material_id="graph-retrieval-meeting",
    text="We discussed whether graph context improves retrieval.",
    visibility="private",
)
materials.add_representation(meeting["id"], "./meeting-notes.pdf", "pdf")
```

## 2. Search for publications

**Why:** explore a topic across multiple scholarly indexes rather than relying on one catalog.

```bash
research discovery search-papers "graph retrieval scientific literature"
```

The default search queries OpenAlex, Crossref, and Semantic Scholar. You can restrict providers with repeated `--provider` options and adjust the network timeout:

```bash
research discovery search-papers "retrieval augmented generation" \
  --provider openalex --provider crossref --timeout 20
```

**Result:** a search session is saved under `.research/discovery/sessions/`. Results from providers are merged using publication identifiers where available; provider status is retained so a failed source does not hide successful results from the others.

Python equivalent:

```python
from remgu import PublicationSearch

session = PublicationSearch(".research").search(
    "graph retrieval scientific literature",
    providers=["openalex", "crossref", "semantic_scholar"],
)
for paper in session["results"]:
    print(paper.get("title"), paper.get("doi"), paper.get("sources"))
```

## 3. Import an existing bibliography

**Why:** reuse references collected in a reference manager or shared by a supervisor.

```bash
research discovery import-bibliography ./references.bib
research discovery import-bibliography ./references.ris
```

**Result:** the importer parses BibTeX (`.bib`, `.bibtex`), RIS (`.ris`), or CSV (`.csv`) and registers the records as paper materials. The command prints how many records were imported or matched. Check the metadata and provenance before relying on an imported reference.

Python equivalent:

```python
from remgu import BibliographyImporter

records = BibliographyImporter.parse("./references.bib")
for record in records:
    print(record["title"], record["authors"], record["year"])
```

## 4. Draft a response to a discussion

**Why:** prepare a considered reply using a seminar discussion and selected papers, while keeping the final wording under human control.

```bash
research draft reply \
  --from graph-retrieval-meeting \
  --with-papers paper-001,paper-002 \
  --format email \
  --language English \
  --style "concise, collegial, evidence-based"
```

Use IDs that exist in your workspace. Configure an LLM provider first with `research llm configure` if you have not done so.

**Result:** ReMgu writes a Markdown draft and YAML metadata under `.research/discovery/drafts/`. The command never sends the message. Private source material is not sent to an external provider unless you explicitly add `--allow-private-external`; a local Ollama provider is allowed without that flag.

Python equivalent:

```python
from remgu import DraftReplyService

record = DraftReplyService(".research").create(
    "graph-retrieval-meeting",
    paper_ids=["paper-001", "paper-002"],
    output_format="email",
    language="English",
    style="concise, collegial, evidence-based",
)
print(record["markdown_path"])
print(record["sent"])  # False: this is only a draft
```

## Public Python imports

Student-facing classes are available from the package root:

```python
from remgu import (
    ResearchMaterialManager,
    PublicationSearch,
    BibliographyImporter,
    DraftReplyService,
    ExtractionService,
    HypothesisManager,
)
```

You do not need to import these classes from internal modules such as `remgu.knowledge`.

## Files and privacy

- Materials: `.research/discovery/materials/*.yaml`
- Search sessions: `.research/discovery/sessions/*.yaml`
- Reply drafts: `.research/discovery/drafts/*.md` and `*.yaml`
- Keep private notes and unpublished manuscripts private. An external LLM may receive source text only when you explicitly authorize that transfer.

Research Discovery currently searches scholarly metadata providers; it is not a full-text search engine and does not guarantee access to publisher PDFs. See [Research Knowledge](knowledge.md) for paper review, extraction, and ontology workflows.


## Advanced workflows

For dataset catalogs, OpenReview, citation graphs, expert assessments, multi-material hypothesis proposals, search decisions, and safe URL retrieval, see the [advanced guide](research-discovery-advanced.md).


## Full-text retrieval

For DOI identifiers, ReMgu also follows the DOI landing-page redirect and attempts HTML extraction.

When a paper is added by arXiv ID or URL, ReMgu resolves bibliographic metadata through the arXiv Atom API, then tries `https://arxiv.org/html/{id}` first—even when the submitted URL points to a PDF. If HTML is unavailable or contains no extractable article text, it falls back to `https://arxiv.org/pdf/{id}`. DOI resolution checks source metadata, the canonical arXiv DOI in DataCite, and then bibliographic matches in Crossref/OpenAlex; weak title/author/year matches are rejected. The CLI reports processing stages on stderr while keeping the material ID on stdout. For publisher pages, ReMgu extracts visible HTML text and can follow declared full-text HTML and PDF links when the page itself contains little or no article text.

PDF text extraction requires the optional `pdf` extra (`pip install remgu[pdf]`). HTML extraction uses the Python standard library. The abstract remains a separate field and is not substituted for full text. The selected full-text URL and retrieval errors are recorded in provenance. Access restrictions, paywalls, anti-bot pages, and scanned PDFs without a text layer can still prevent extraction.

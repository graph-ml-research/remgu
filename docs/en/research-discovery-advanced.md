# Research Discovery: advanced literature and dataset workflows

This guide explains the additional tools in ReMgu. Network adapters are independent: a provider failure is reported separately and does not erase results from other providers. Live services can change their schemas, impose rate limits, or require credentials; tests use mocked responses and do not claim that a live provider was reachable during the test run.

## Search datasets

Use this when a paper suggests an experiment but you still need a dataset with a traceable source, license, version, and size.

```bash
research discovery search-datasets "graph benchmark"
research discovery search-datasets "citation network" --provider huggingface --provider zenodo
```

Python:

```python
from remgu import DatasetSearch

result = DatasetSearch().search("graph benchmark")
for dataset in result["results"]:
    print(dataset["title"], dataset["provider"], dataset["license"], dataset["size_bytes"])
```

Supported catalogs: Hugging Face Datasets, Zenodo, OpenML, Kaggle, and DataCite. Kaggle requires API credentials passed to `DatasetSearch(kaggle_username=..., kaggle_key=...)`. Metadata not supplied by a catalog remains `None`; ReMgu does not guess missing license, split, size, or version values. Split metadata is included when exposed by the provider response.

## Search OpenReview

Use this to find conference submissions and review records that may not yet be represented as conventional journal articles.

```bash
research discovery search-openreview "graph retrieval" --venue ICLR --year 2025
```

```python
from remgu import OpenReviewAdapter

submissions = OpenReviewAdapter().search(
    "graph retrieval", venue="ICLR", year=2025, status="accept"
)
```

The adapter filters the records returned by OpenReview. Availability and the meaning of venue/status fields depend on the public API response.

## Search more precisely and plan multiple queries

```python
from remgu import PublicationSearch

session = PublicationSearch(".research").search(
    "graph learning improves retrieval",
    concepts=["knowledge graph", "scientific literature"],
    methods=["contrastive learning"],
    author="Ada Lovelace",
    year_from=2020,
    year_to=2025,
)
```

The query planner creates focused variants and stores them in `planned_queries`. DOI, author, exact year, and year-range filters are applied to normalized results. This is a metadata search, not a guarantee of full-text coverage.

## Inspect citations and ranking

```python
from remgu import CitationSearch, CitationService, ExplainableRanker

citations = CitationSearch().citations("DOI:10.1234/example")
references = CitationSearch().references("DOI:10.1234/example")
graph = CitationService().build_graph("paper-root", citations, references)

ranked = ExplainableRanker().rank(
    candidates,
    ["graph", "retrieval"],
    origin_ids={"paper-root"},
)
print(ranked[0]["ranking_factors"])
```

Citation retrieval uses Semantic Scholar's public API. The ranking output includes a score and factor breakdown (title and abstract overlap, full-text availability, relation to seed papers, and user rating); it is a transparent heuristic, not a validated scientific quality score.

## Assess evidence and combine materials into a hypothesis proposal

```python
from remgu import ExpertAssessmentManager, MultiMaterialHypothesisBuilder

assessment = ExpertAssessmentManager().create(
    "paper-001", author="student@example.edu", rating=4,
    rationale="The method and evaluation are clearly described.",
    context="Literature review for the seminar project.",
    evidence=[{"source_id": "paper-001", "quote": "the exact supporting passage",
              "pdf_page": 4, "char_start": 120, "char_end": 165}],
)

proposal = MultiMaterialHypothesisBuilder().build(
    "Graph context improves retrieval robustness",
    [
        {"id": "paper-001", "type": "paper"},
        {"id": "meeting-001", "type": "discussion"},
        {"id": "dataset-001", "type": "note", "role": "dataset observation"},
    ],
    reasoning="The paper motivates the method; the discussion identifies the gap; the note records the dataset limitation.",
    limitations=["The effect still needs a controlled experiment."],
)

from remgu import KnowledgeStore, ProposalManager
proposal_id = MultiMaterialHypothesisBuilder().persist(
    proposal, ProposalManager(KnowledgeStore(".research"))
)
# Later, after a human review:
# ProposalManager(KnowledgeStore(".research")).review(proposal_id, "accept", reviewer="student")
```

An assessment records author, rating, rationale, context, and evidence coordinates (`page`/`pdf_page` and an optional zero-based character range). Each creation and status change is appended to a hash-chained JSONL audit log. A supplied signature is stored as metadata; ReMgu does not issue or cryptographically verify expert signatures.

To put a proposal into the normal review lifecycle, pass it to `persist()` with a `ProposalManager`; then accept or reject it explicitly. It remains a proposal until reviewed:

## Record decisions in a search session

Candidate decisions are explicit and auditable:

```bash
research discovery decide search-123 10.1234/example save --note "Relevant to the methods section"
research discovery decide search-123 10.1234/other reject --note "Different task"
```

Python:

```python
from remgu import SearchSessionManager
SearchSessionManager().decide("search-123", "10.1234/example", "register")
# For a relationship, provide an existing material ID:
# SearchSessionManager().decide("search-123", "10.1234/example", "link",
#                               target_material_id="seminar-notes")
```

Allowed decisions: `open`, `save`, `register`, `link`, and `reject`. `open` launches the candidate URL in the default browser; `register` creates or matches a local Paper material; `link` registers/matches the Paper and adds a typed link to an existing material. `save` records the decision in the session.

## Import ResearchRabbit, Google Scholar, and eLibrary exports

Use a CSV, BibTeX, or RIS export rather than scraping a logged-in website:

```bash
research discovery import-bibliography ./researchrabbit-export.csv
research discovery import-bibliography ./scholar-export.ris
```

The CSV importer recognizes common title, author, year, DOI, URL, and abstract column names. Scholar and eLibrary exports vary; inspect imported records before treating them as authoritative.

## Safe URL retrieval and legacy workspaces

`SafeURLFetcher` accepts HTTP(S), rejects private/reserved/local DNS answers, and pins the validated public IP for the TCP connection while retaining the original hostname for TLS SNI and certificate checks. Every redirect is resolved and validated again. Timeout, redirect-count, and response-size limits apply. This prevents a DNS answer from changing between validation and connection in the default transport, but it is not an egress firewall or a complete network sandbox; use an egress proxy for hostile environments.

`WorkspaceCompatibilityChecker().inspect(path)` performs a read-only scan of known folders, YAML syntax, current knowledge schemas, typed knowledge references, and links between discovery materials. It does not migrate files and cannot prove compatibility with every historical release without a fixture from that release. Keep a backup before running migrations or changing old workspaces.

## Limits and validation

- External adapters are tested with mocked provider responses; live API uptime and current provider schemas are not guaranteed by unit tests.
- Kaggle requires credentials. Rate limits and provider-specific retry-after delays are handled where HTTP responses expose them.
- Search cancellation stops pending work and returns without waiting for timed-out worker threads; an already-running HTTP request can continue until its configured socket timeout.
- URL fetching pins the validated DNS address at the socket layer; it still cannot provide network-level isolation or replace an egress policy.
- Citation fallback providers are supplied as callbacks in `CitationSearch(fallback_providers={...})`; callbacks must return normalized records. No provider uptime or live fallback is assumed.
- The assessment audit chain detects accidental or unsophisticated modification; it is not a digital-signature or non-repudiation system.
- Expert assessments and proposals are review records, not substitutes for supervisor review or experimental validation.

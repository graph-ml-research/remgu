# Changelog

## 0.8.3 - Interactive knowledge graph refinement

- Replaced circular concept markers with rounded, text-wrapped rectangular nodes sized by estimated importance.
- Prioritized the most relevant article concepts and limited the overview graph to a readable set; secondary items remain available in article details.
- Added deterministic collision-aware node relaxation, boundary-to-boundary curved directed edges, arrowheads, and visible relation labels.
- Kept the concept explanation panel at a fixed height so changing the hovered item no longer shifts the graph.
- Added synchronized highlighting of matching article-summary sentences when a concept is hovered, focused, or selected.
- Preserved the compact overview and the cached LLM synthesis integration.
- Added UI regression assertions for rectangular nodes, relation labels, directed edges, fixed preview sizing, and cross-section highlighting.

## 0.8.2 Collision-safe concept graph and cross-section focus

- Replaced force-relaxed node placement with deterministic, row-aligned placement that accounts for each rounded rectangle's dimensions; disconnected concepts are grouped separately.
- Added collision checks for relation-label boxes against nodes and other labels, with alternate label positions and a reserved fallback lane.
- Kept directed edges boundary-to-boundary and retained visible relation predicates in compact label pills.
- Added pinned concept focus: matching article sections and individual statements remain visible, and the exact matched concept phrase is highlighted. Hover previews remain transient; clicking pins or clears focus.
- Added safe Unicode subscript/superscript formatting for supported formula indices while preserving the original stored text.
- Added regression checks for layout collision validation, relation-label collision handling, focus filtering, exact phrase highlighting, and mathematical typography.

## 0.8.1 - Interactive knowledge graph refinement

- Replaced circular concept markers with rounded, text-wrapped rectangular nodes sized by estimated importance.
- Prioritized the most relevant article concepts and limited the overview graph to a readable set; secondary items remain available in article details.
- Added deterministic collision-aware node relaxation, boundary-to-boundary curved directed edges, arrowheads, and visible relation labels.
- Kept the concept explanation panel at a fixed height so changing the hovered item no longer shifts the graph.
- Added synchronized highlighting of matching article-summary sentences when a concept is hovered, focused, or selected.
- Preserved the 0.7.2 compact overview and the 0.7.4 cached LLM synthesis integration.
- Added UI regression assertions for rectangular nodes, relation labels, directed edges, fixed preview sizing, and cross-section highlighting.

# 0.8.0 - LLM-powered paper synthesis, neat concept map

- Reworked article cards around a concise key-contribution summary and interactive concept map.
- Grouped and deduplicated key ideas, methods, datasets, and results; moved extraction metadata and full records behind expandable details.
- Added hover, focus, and click explanations for concept-map nodes, including article-specific connected relations.
- Preserved the complete 0.7.2 compact scientific article overview, including its key contribution, deduplicated sections, interactive extracted-concept graph, hover/focus/click explanations, and expandable provenance.
- Integrated cached LLM paper synthesis as an additional layer rather than replacing the compact article overview.
- Merged synthesis concepts and name-resolved relations into the existing article concept map; the graph remains grounded in extracted entities and explicit LLM synthesis output.
- Added on-demand synthesis generation and regeneration with private-paper external-provider consent.
- Added regression tests for both the 0.7.2 overview and the 0.7.3 synthesis service/API.

## 0.7.1 - Contextual research notes and integrated simulator

- Research notes created from an open material, concept, or relation card are linked to that entity automatically.
- Notes can additionally link to materials, concepts, and relations by ID; linked relations are persisted.
- The Research UI now exposes the existing graph-dependency simulator with configurable runs and saved JSON results under `simulations/`.
- Note creation clears stale filters so the new note is immediately visible.
- Rebuilt paper cards into separate sections for hypothesis/key idea, method and architecture, dataset and experimental setup, results, concepts, and article-specific relation graph.
- Paper cards now use the latest saved analysis proposal and explicitly linked knowledge records; absent information is labeled as not reported instead of being inferred.
- Added regression coverage for structured review API data and all six card sections.

## 0.7.0 - Research workspace improvements

- Expanded the ontology graph with server-side text, node type, relation type, status and provenance filters, multi-level neighbour expansion, collapsible type/status groups, and interactive node/edge evidence details.
- Added lifecycle status changes and explicit links from Research UI notes to existing materials, concepts, relations, claims and results.
- Added inclusive date-range filtering to the Research UI LLM usage summary and type/year filters plus evidence details to local literature ranking.
- Made `research show PAPER_ID` open the matching live record in the material list; material cards show bibliography, text/analysis state, linked entity counts, text preview and proposal history.
- Extended concept matching to legacy proposal payloads that store concepts and relations in typed collections; relation creation now requires the extracted concept to have been accepted into the canonical ontology. Added a fingerprinted TF-IDF index with automatic invalidation when canonical concepts change.
- Added regression coverage for legacy proposal review, legacy matching, graph filters, usage periods and material deep links.
- Added the local Research UI overview with materials, proposals, ontology concepts and relations, and hypotheses.
- Expanded the default paper-extraction prompt to request a complete one-pass review: summary, formulas, experiments, critical review, interpretations and provenance-oriented evidence.
- Added local TF-IDF and ontology-neighbour matching for extracted concepts, with optional batched LLM evaluation, privacy checks and proposal-scoped caching.
- Added reproducible local literature ranking with weighted Jaccard components and missing-feature weight renormalization.
- Added `research show`, `research match` and `research literature` CLI workflows and public top-level API imports.
- Reworked both README language versions to present core scenarios and link to the detailed examples catalogues.
- Added an end-to-end paper-review demonstration script and bilingual student-oriented guidance.
- Added reuse of an already-running Research UI and explicit rejection of unrelated port conflicts.
- Added LLM preflight token/cost estimates, unknown-cost tracking and date-range usage summaries from the existing request queue.
- Restored the concise bilingual README layout with workflow navigation, student-facing examples and translated documentation parity.
- Added per-class regression test modules for previously untested value objects, dashboard handlers, snapshot models and renderer contracts.
- Shortened long test module names and verified one class per Python file, class-owned functions, documented signatures and TestCase-based tests.
- Added navigable entity cards with reverse links across concepts, source materials, proposals, relations, claims, results and hypotheses.
- Added URL deep links for entity cards and resolution of both canonical KnowledgeStore papers and Discovery-managed materials.
- Wrapped proposal review in a rollback-capable transaction over the complete `knowledge/` tree, including canonical entities, proposal state, history, paper notes and directory structure.
- Coordinated KnowledgeStore writes with active review transactions inside the process.
- Added fault-injection tests proving rollback after canonical entities and proposal state have already been written.
- Updated the bilingual technical-specification compliance audit.

## 0.6.2 - 'research add'

- Added the short `research add` command; it accepts a URL or identifier without requiring `discovery add paper` or provider flags.
- Kept `research discovery add` and existing `--arxiv`, `--doi`, and `--url` options for compatibility.
- Added source-type detection for arXiv HTML/abstract/PDF URLs, DOI links, direct PDF URLs, and common scholarly repositories and publisher pages.
- Any arXiv URL form, including `/pdf/` and `/html/`, resolves to the same arXiv record and attempts HTML full text before PDF fallback.
- Unknown URL sources now fail with an actionable explanation instead of being fetched under an unclassified assumption.
- Simplified the documentation
- Added examples

## 0.6.1 - LLM provider

- Enforced explicit consent before sending private Discussion/Paper content to an external LLM provider.
- Fixed provenance identifiers for knowledge extracted from Research Discovery materials; claims from non-Paper sources are no longer incorrectly assigned a `paper_id`.
- Expanded the Hypothesis lifecycle with `under_review`, `accepted`, and `planned` states.

## 0.6.0 - Research Discovery

- Enforced PEP 8 blank-line spacing: one blank line between class methods and two blank lines between top-level class/function definitions.
- Added regression coverage for definition spacing across `src/`, `tests/`, and `examples/`.
- Added explicit `Returns` documentation to every production function and method, including methods returning `None`.
- Return documentation now describes the returned value or explicitly states that no value is returned.
- Added a regression test requiring exactly one non-empty `Returns` section for every production function.
- Preserved existing return documentation and all implementation behavior.
- Removed duplicate `Args` sections from 96 production docstrings across 26 modules.
- Kept the original, more specific parameter documentation and removed the redundant generated parameter block.
- Normalized the retained docstrings into readable, properly indented multiline source.
- Added regression checks for repeated `Args` sections and repeated parameter entries throughout source, tests, and examples.
- Reformatted all 438 generated multiline docstrings as physically multiline triple-quoted strings.
- Kept existing docstring content and prior class/method documentation while making `Args` sections readable in source files.
- Added a regression test that rejects one-line source literals containing escaped newlines when used as multiline docstrings.
- Documented every class in the production package with a class-purpose docstring.
- Documented every production function and method with a description and parameter entries for its complete signature (excluding the implicit `self`/`cls`).
- Preserved existing documentation and comments, extending existing docstrings rather than deleting prior comments.
- Added an AST regression test for class, function, and parameter documentation coverage.
- Connect PDF/HTML full-text ingestion in Research Discovery to LLM paper extraction.
- `extract_paper` now resolves papers from both the canonical KnowledgeStore and Research Discovery catalog.
- Full text captured by `PaperMetadataResolver` is passed to the extraction prompt; page-labelled local `attachments/source.txt` takes precedence when present.
- Fail clearly when a paper has no extractable article text instead of silently analyzing only metadata/notes.
- Add regression coverage for extracting a PDF-only Research Discovery paper.
- Moved all module-level helper functions in Research Discovery into their owning service classes.
- Converted the remaining function-style tests to `unittest.TestCase` methods.
- Added AST regression tests requiring every Python function to be declared inside a class, limiting each Python file to one class, and retaining the filename convention.
- Preserved the 0.8.9 HTML-first arXiv/publisher retrieval and PDF fallback behavior.
- Added HTML-first full-text retrieval for arXiv: Atom metadata, arXiv HTML extraction, then PDF fallback.
- Added standard-library HTML article text extraction and publisher full-text HTML/PDF representation fallback, including DOI landing pages.
- Extracted all available PDF pages (bounded to 250,000 characters) when the optional `pdf` extra is installed.
- Kept abstracts separate from full text; failed extraction no longer stores an abstract as article text.
- Recorded the URL used for full-text extraction and representation retrieval errors in provenance.
- Added metadata resolution when registering papers by arXiv ID, DOI, publisher URL, or direct PDF URL.
- Made `--title` optional for paper records when a source identifier or URL is supplied.
- Added Crossref and DataCite DOI lookup, arXiv Atom metadata lookup, HTML citation metadata parsing, and optional PDF metadata/text extraction through the `pdf` extra.
- Preserved original URLs and source identifiers, detected duplicate papers by DOI, arXiv ID, and URL, and attached new representations to existing records.
- Added the `pdf` optional dependency group; `all` now includes it.
- Captured publisher-provided PDF/full-text links as additional representations.
- Replaced generated helper-test filenames with short, role-based names (for example, `fake_pdf_page.py` and `empty_probe_adapter.py`).
- Updated every affected import and retained one class per Python file.
- Kept the filename convention regression test: no Python filename may begin with `_`, except `__init__.py`.
- Renamed Python modules and test files so filenames do not begin with `_`, except `__init__.py`.
- Added a regression check for the filename convention.
- Enforced the one-class-per-Python-file rule across `src/` and `tests/`.
- Split multi-class production modules into focused class modules while preserving their public import paths.
- Split test cases and test doubles into separate one-class files.
- Added a repository convention test that counts nested and top-level class declarations.
- Added page/PDF-page and character-range coordinates to expert evidence fragments, plus an append-only hash-chained assessment audit log with reviewer metadata.
- Replaced DNS check-then-connect URL retrieval with a pinned-IP HTTP(S) transport that preserves TLS hostname verification and revalidates every redirect.
- Added configurable citation fallback callbacks and explicit provider provenance on returned records.
- Connected heterogeneous hypothesis proposals to `ProposalManager` so they enter the normal human review lifecycle.
- Made search-session `open`, `register`, and `link` decisions perform their corresponding browser/local-workspace actions; `link` requires an existing target material.
- Expanded workspace inspection to validate current knowledge schemas, typed references, and discovery-material links without modifying the workspace.
- Updated EN/RU advanced guides and package metadata to 0.8.4.
- Added regression tests for evidence coordinates/audit integrity, pinned DNS behavior, citation fallback, proposal review, decision side effects, and semantic workspace validation.
- Exposed Research Discovery entry-point classes (`ResearchMaterialManager`, `PublicationSearch`, `BibliographyImporter`, `DraftReplyService`) from `remgu`.
- Split Research Discovery tests by production class and converted them to `unittest.TestCase` test cases.
- Added student-oriented Research Discovery guides in English and Russian, with CLI and Python API scenarios, motivation, examples, and expected outputs.
- Added Research Discovery scenario navigation to both README language versions.
- Added `research draft reply` for preparing editable Discussion-based reply, email, and message drafts with optional Paper context. Drafts are stored locally and are never sent automatically.


## 0.5.0 — Research knowledge foundation

- Added a file-backed knowledge layer isolated under `.research/knowledge/`.
- Added typed entity storage, validation, paper CSV import, proposal review, lexical retrieval and context assembly.
- Added Research Exchange ZIP bundles with manifest checksums, visibility filtering, dry-run import and conflict proposals.
- Added addressed `research archive --person/--project` exports that combine knowledge with the existing experiment archive adapter; the legacy no-filter archive path remains unchanged.
- Added provider configuration and a persistent LLM request queue foundation; API keys are stored outside the project tree.
- Added a standard-library OpenAI-compatible chat-completions adapter.
- Existing experiment lifecycle, simulation, dashboard and presentation exports remain intact.
- Complete the file-backed ontology workflow: typed schemas, provenance and visibility validation, explicit schema migration preview/apply, aliases and duplicate-candidate warnings.
- Add structured paper and researcher-notes extraction into proposals; preserve raw LLM responses and keep canonical knowledge unchanged until human review.
- Add partial proposal acceptance/rejection, validation before commit, and a durable review audit trail.
- Add persistent queue execution, interrupted-request recovery, retry/cancel, quota handling, daily request/token limits, user-priced token-cost accounting, explicit fallback configuration and provider-specific adapters for DeepSeek, OpenAI, Mistral, Perplexity, GigaChat and Ollama.
- Add cross-paper analysis proposals, privacy-filtered external-LLM context, bounded lexical/graph retrieval, manually linked ideas, hypothesis lifecycle and explicit ReMgu run/result links.
- Harden Research Exchange with transitive dependency closure, recipient visibility checks, checksums, import preflight, canonical-record and paper-note conflict proposals, nested archive validation and targeted run filtering. Private references are pruned from exported records rather than leaked.
- Add optional PDF attachment/text extraction and Telegram Desktop JSON import as private proposals; neither is required for the base install. Add real v1→v2 schema migration and reviewed-but-not-auto-applied schema-extension proposals.
- Preserve the existing experiment lifecycle, archive format, Markdown/static-site exports and dependency-free core.

## 0.4.0

- Group tests into domain-specific subpackages (`renderer`, `selector`, `simulation`, `experiment`, `research`, `dashboard`, `cli`, and `core`).
- Add the `SimulationWorld` interface and make `GraphWorld` its first implementation.
- Add `WorldRenderer` as a generic HTML/text fallback for any `SimulationWorld`.
- Make `ArchitectureAdapter` inherit from `ModelAdapter`; keep framework-specific adapters on the shared architecture base.
- Improve beginner-facing README navigation, glossary, first-run example, and clarify that simulation is optional.
- Explain the actual scope of `CriticalBridgeCheck` and the shared world/rendering contract.
- Add experiment from the 2026 paper

## 0.3.1

- Made framework-specific architecture adapters inherit from `ArchitectureAdapter` and added a shared `Renderer` base class for visual renderers.
- Added `DashboardServer.run()` and `@DashboardServer.track()` to manage the local dashboard and resource sampling automatically; added `log_metrics()` for concise metric updates.
- Added `correct_predictions` and `rare_examples` selection strategies and documented all supported strategies with required fields.
- Reworked the Russian and English simulator/dashboard guides around student scenarios, commands, expected page content, and interpretation rather than implementation details.
- Moved the simulator/dashboard overview into the main README flow before documentation and license sections.

## 0.3.0

- Added `ModelAdapter.get_architecture_dot()` and automatic best-effort detection for already-loaded PyTorch and TensorFlow/Keras modules; unsupported models return `None`.
- Added bounded `TopKSelector`-based diagnostic example selection and paginated HTML tables in reports and the live dashboard.
- Added the `monitor` extra with `psutil` and `pynvml`; GPU metrics no longer depend on shelling out to `nvidia-smi`.
- Added `param_types` (`hot`, `structural`, `view`) to `SimulationConfig` and improved dashboard controls, top resource strip, and progressive disclosure.
- Clarified static-result versus live-training dashboard workflows and strengthened HTML text escaping guidance.
- Added CLI commands to run controlled graph simulations, generate offline HTML reports, and start a loopback-only live dashboard.
- Added bounded-memory example selection and deterministic in-memory synthetic examples.
- Added dependency-free SVG renderers for graphs, metrics, DOT architecture subsets, and 2D embedding coordinates.
- Added framework-neutral architecture introspection and best-effort CPU/RAM/GPU resource monitoring.
- Added a static report with historical duration/peak resource summaries and separate diagnostic event rendering.
- Added an SSE dashboard with separate Probe diagnostics, bounded event history, and allowlisted optional hot-parameter/lifecycle controls.
- Escaped dynamic HTML text and used `textContent` for browser updates; restricted the server to loopback by default.
- Kept visualization, GPU monitoring, and model-framework integrations optional.

# Research knowledge base

The knowledge layer is stored below `.research/knowledge/`. YAML is canonical for typed entities and relations; each paper has a `paper.md` file for researcher notes and an optional `attachments/` directory. The layer is additive: it does not change the experiment/run data model or replace the existing run lifecycle.

## Core model

Supported entity types: `paper`, `concept`, `instance`, `method`, `algorithm`, `architecture`, `operator`, `formula`, `dataset`, `metric`, `result`, `claim`, `comment`, `idea`, `hypothesis`, `project`, `person`, `experiment`, `relation`, and `proposal`.

Important distinctions:

- `Concept` is an abstract notion; `Instance` is a concrete member of a concept.
- `Claim` records what paper authors assert. It is not automatically treated as an independently established fact.
- `Result` stores a measured outcome separately from a claim or interpretation.
- `Comment` is a researcher observation. `Idea` is an actionable research direction. `Hypothesis` is a testable proposition with its own lifecycle.
- `visibility` (`private`, `shared`, `public`) is independent of `applies_to` (people/projects).

Every canonical entity has a stable ID, type, `created_at`, `updated_at`, `schema_version`, and provenance when applicable. Unknown paper metadata is preserved under `extra`. Formula entities store LaTeX and symbol descriptions; ReMgu does not perform symbolic algebra or proofs.

## Import papers

```bash
research papers import papers.csv
research papers import papers.csv --mapping papers-mapping.yaml
```

The mapping is from canonical fields to actual CSV header names. `title` is required; other columns are optional. Example `papers-mapping.yaml`:

```yaml
title: Paper title
authors: Authors
year: Year
doi: DOI
url: Link
abstract: Abstract
comments: My notes
```

For Google Sheets, download the sheet as CSV and use the same mapping; no Google API connector is required. Unmapped columns are retained in `extra`. A `comments` column becomes a separate private `Comment` entity linked to the paper. Re-import is idempotent and does not overwrite existing records. The source CSV is never modified.

A paper's metadata is in `knowledge/paper/<paper-id>.yaml`; researcher notes are in the adjacent `paper.md`. Notes are private by default (`notes_visibility: private`).

### PDF attachments

```bash
research papers attach-pdf paper-2410.05779 paper.pdf
research papers attach-pdf paper-2410.05779 paper.pdf --extract-text
```

PDF attachment works without additional packages. Page-labelled text extraction requires the optional extra:

```bash
pip install 'remgu[pdf]'
```

The extracted text is stored as `attachments/source.txt` and may be included in the paper extraction prompt. A PDF parser is not part of the base installation. To automatically retrieve title and text from a direct PDF link, install `remgu[pdf]`; without it, the link is still stored and metadata is filled from the available HTML/DOI/arXiv page.

## LLM providers and durable queue

The base installation uses the Python standard library for HTTP requests. ReMgu first checks provider environment variables (for example, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `PERPLEXITY_API_KEY`, `GIGACHAT_CREDENTIALS`, and `GEMINI_API_KEY`). An environment key takes precedence over a saved key and is never copied into a file. If no environment key or saved user key exists, the CLI asks for one through a hidden prompt and stores it outside the project at `~/.config/remgu/keys.yaml`; on Unix, ReMgu attempts to set mode `0600` and reports if owner-only permissions cannot be verified. This is a regular file, not an operating-system secret vault. Project `llm.yaml` contains provider names, models, endpoints, generation settings and task routing, but no API keys.

Examples:

```bash
# DeepSeek
research llm configure --provider deepseek --provider-type deepseek --model <model-id>

# OpenAI
research llm configure --provider openai --provider-type openai --model <model-id>

# Mistral or Perplexity
research llm configure --provider mistral --provider-type mistral --model <model-id>
research llm configure --provider perplexity --provider-type perplexity --model <model-id>

# GigaChat (Authorization Key is entered at the hidden prompt)
research llm configure --provider gigachat --provider-type gigachat --model <model-id> --scope GIGACHAT_API_PERS

# Local Ollama
research llm configure --provider local --provider-type ollama --base-url http://localhost:11434 --model <model-id>

# Any explicitly configured OpenAI-compatible endpoint
research llm configure --provider gateway --provider-type openai_compatible --base-url https://example.invalid/v1 --model <model-id>
```

For GigaChat, TLS certificate verification remains enabled. If the host requires a separate trusted CA bundle, pass `--ca-bundle /path/to/ca.pem`; do not disable certificate verification.

A provider can be assigned to a specific task by repeating `--task`:

```bash
research llm configure --provider local --provider-type ollama --model <model-id> --task relation_analysis
```

Request-volume controls:

```bash
research llm pricing --provider deepseek --model <model-id> --input-per-million 0.28 --output-per-million 0.42 --currency USD
research llm limits --max-requests-per-day 30 --max-tokens-per-request 6000 --max-cost-per-day 5.00 --currency USD
research llm limits --clear
```

Prices are supplied by the operator per provider/model; ReMgu does not scrape or assume current tariffs. Before sending a request, ReMgu shows an approximate input-token count (estimated from text length), the maximum output-token count and an estimated cost when both prices are configured. This is an estimate, not an exact tokenizer or a billing guarantee. Actual usage counters are recorded when the provider returns them. If pricing or usage is unknown, cost is recorded as unknown rather than zero. The daily cost limit is fail-closed if a price is missing or a completed request has unknown usage. It is a stop threshold for subsequent requests, not a hard per-call ceiling: actual cost is known only after a response. Daily request/cost accounting uses UTC dates.

Review actual usage for a date range from the persisted queue; no separate usage log is created:

```bash
research llm usage
research llm usage --since 2026-01-01 --until 2026-12-31
```

The command totals available input/output tokens and known costs for completed requests. Requests with unknown cost are reported separately.

Requests are persisted before sending. On restart, requests left in `running` are returned to `pending`. Failures remain inspectable and can be retried:

```bash
research llm status
research llm queue
research llm dispatch --limit 10
research llm run llm-request-001
research llm retry llm-request-001
research llm cancel llm-request-001
```

HTTP 429/quota errors and configured request-limit violations move a request to `waiting_for_quota`. Fallback is disabled by default; enable it only with an explicit provider allow-list:

```bash
research llm fallback --enable --providers local
research llm fallback --disable
```

Fallback is disabled for requests marked private. A private paper or private researcher notes are not sent to an external provider unless the user explicitly passes `--allow-private-external`. Only loopback Ollama endpoints are treated as local; a remote Ollama server is treated as external.

## Extraction and human review

Paper extraction and researcher-notes extraction are separate operations:

```bash
research extract papers/paper-2410.05779/
research extract --comments papers/paper-2410.05779/
```

Paper extraction uses one required LLM request for a complete analysis: a short explanation, structured summary, key formulas, normalized experiments and results, critical review, interpretations, and entities (concepts, instances, methods, algorithms, architectures, operators, formulas, datasets, metrics, author claims, results and typed relations). Numerical records preserve dataset, metric, baseline/proposed values and source evidence when the paper reports them. Missing values are not invented. Notes extraction proposes `Comment` and `Idea` records separately; it must not turn every comment into a hypothesis.

The response is parsed as JSON and checked. The original model response is preserved under `.research/knowledge/llm/responses/` if parsing or validation fails. A successful extraction creates a `proposal`; it never writes to the canonical ontology.

```bash
research proposal list
research proposal show proposal-001

# Accept the whole proposal after review
research proposal accept proposal-001 --reviewer person-mas

# Accept or reject selected items only; repeat --select for multiple IDs
research proposal accept proposal-001 --select candidate-concept-abc123 --reviewer person-mas
research proposal reject proposal-001 --select relation-xyz789 --reviewer person-mas
```

Before acceptance, ReMgu checks entity schemas, IDs, references and relation predicates. Selected items are validated as a batch before any canonical write. Partial decisions can be continued later. Review events, accepted/rejected entities, reviewer, timestamp and manual-edit flag are stored under `knowledge/history/`.

## Ideas, hypotheses and experiments

```bash
research ideas create --text "Compare random walk and degree sorting" --visibility private \
  --paper paper-001 --concept concept-014 --method method-003 --experiment run-021
research ideas list --person person-ivan
research ideas list --project graph-mamba-experiments
research ideas list --related-to idea-017

research hypothesis create --from idea-017 --text "Degree sorting improves robustness"
research hypothesis link-run hypothesis-001 run-021
research hypothesis link-result hypothesis-001 result-004
research hypothesis status hypothesis-001 testing
research hypothesis status hypothesis-001 supported --interpretation "The pre-defined robustness criterion was met."
```

Ideas can link to papers, concepts, methods, hypotheses, experiments (ReMgu run IDs), people, projects and other ideas. Ideas, comments, hypotheses and person records are private by default; set `--visibility shared` explicitly before including them in a student exchange.

A hypothesis can be `proposed`, `active`, `testing`, `supported`, `rejected`, `inconclusive`, or `archived`. Moving it to `supported`, `rejected` or `inconclusive` requires an explicit interpretation. A completed run does not automatically confirm a hypothesis. The knowledge layer stores run IDs and optional short annotations, not duplicate metrics or artifacts.

## Search and cross-paper analysis

```bash
research search "random walk graph"
research search "Graph Mamba" --type paper
research context "Graph Mamba sequence generation" --limit 20 --max-chars 12000
research analyze papers paper-graph-mamba paper-neuralwalker
```

The built-in search is deterministic lexical matching over names, titles, aliases, metadata, Markdown notes and selected text fields. Context retrieval adds directly connected relations and respects a character budget. It is **not semantic search**: embeddings and vector databases are not required or included. Cross-paper analysis produces a proposal only.

## Research Exchange and privacy

```bash
research exchange export --person person-ivan --project graph-mamba-experiments --recipient person-ivan --output ivan-exchange.zip
research exchange import ivan-exchange.zip --dry-run
research exchange import ivan-exchange.zip
```

The bundle contains a manifest, SHA-256 checksums, permitted knowledge entities and the relevant experiment archive. For addressed exports, experiment runs are filtered to run IDs explicitly linked from included ideas and hypotheses; unrelated runs and all-runs summary reports are not included. Required referenced entities are included transitively when their visibility permits it.

- `private` is excluded by default.
- `shared` ideas/comments/hypotheses are included only when addressed to the selected person/project.
- Person records are private by default; their IDs may remain as the archive recipient without exporting the person's metadata.
- `public` records may be included according to the filters.
- An idea's applicability never overrides its visibility.
- References to excluded private records are omitted rather than leaking their contents.
- API keys, `llm.yaml`, queue records and raw LLM responses are never included.
- Conflicts become proposals; existing records are not overwritten and deletions are not propagated.
- Import validates the outer and nested ZIP paths, checksums, schemas and references before applying changes.

`research archive` without person/project/paper filters retains the legacy experiment-only archive format. A filtered `research archive --person ...` produces a Research Exchange bundle. Markdown and static-site exports remain separate, one-way presentation formats.

## Telegram Desktop export

```bash
research telegram import result.json --chat "Research group"
```

This accepts Telegram Desktop JSON exports. Messages become private `Comment` proposals with message provenance and extracted links. Nothing is written directly to canonical knowledge, and no Telegram account/API connection is attempted.

## Schema validation and migrations

```bash
research knowledge check
research knowledge migrate
research knowledge migrate --apply
```

`knowledge migrate` is preview-only by default. `--apply` explicitly writes the planned migration. Validation reports YAML file paths, missing fields, invalid visibility/provenance, duplicate IDs, unresolved or mistyped references, unsupported predicates and possible duplicate candidates. Similar names and aliases are warnings, not automatic merges.

## Scope and limitations

- No database, server, mandatory external service, embedding model or additional base dependency.
- Whoosh and embedding-based retrieval remain optional future enhancements; the built-in lexical mode is always available.
- Google Sheets is supported through CSV export and column mapping, not through a direct Sheets API connector.
- PDF extraction is optional and requires `pypdf`.
- Telegram support is for exported JSON files, not live message synchronization.
- The system stores formulas; it is not a computer algebra system.
- Real-provider integration tests are not part of the local test suite. Unit and workflow tests use deterministic stubs/mocks.


## Match extracted concepts to the ontology

Matching is a separate step after extraction. It uses local character n-gram TF-IDF and one-hop graph neighbours to retrieve candidates. The candidate list is ranked and explained, but it does not merge or modify canonical concepts.

```bash
research match proposal-001
research match proposal-001 --concept candidate-concept-abc123
research match proposal-001 --llm --provider deepseek
research proposal show proposal-001
```

The optional `--llm` mode evaluates all pairs in one request through the existing queue; local candidates remain available if the request fails. The result is stored in the proposal under `match_candidates` with a pending-review status. A researcher must decide whether a candidate is equivalent, broader/narrower, part of, related, or unrelated before changing the ontology. The local matcher requires no embeddings service or additional dependency.

## Open the Research UI

```bash
research show
research show --no-browser --host 127.0.0.1 --port 8765
```

The local page lists papers, proposals and hypotheses. It is a lightweight workspace overview; it does not replace the CLI review workflow. The server binds to loopback by default and remains active until Ctrl+C.

## Rank related local publications

```bash
research literature paper-001 --limit 20
```

The score combines four components: concept Jaccard (0.40), directed relation Jaccard (0.30), method/algorithm Jaccard (0.20), and normalized topic/domain Jaccard (0.10). The weights are configurable starting values, not scientific constants. A component is omitted when either material lacks that feature set; the remaining weights are renormalized. Results include component scores, shared feature IDs and a formula version. External literature search remains a separate Research Discovery workflow.

## LLM paper synthesis

Open a paper in `research show` and choose **Generate AI synthesis**. ReMgu uses the configured provider to create a cached, source-grounded overview: key contribution, ranked ideas, methods, datasets, results, limitations, concept explanations, local cross-paper connections, contradictions and open questions. Configure a provider with `research llm configure`; an optional task-specific provider can be assigned to `paper_synthesis` in the LLM task configuration.

Synthesis is stored separately under `knowledge/synthesis/` and never changes canonical entities or accepts claims automatically. Each synthesis records its provider, model, request and source fingerprint. It is reused while the source fingerprint remains unchanged; use **Regenerate AI synthesis** to request a fresh analysis. Private papers are not sent to external providers without explicit permission. Interpretations are labelled as LLM synthesis, and unsupported sections remain empty rather than being fabricated.

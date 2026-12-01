# Research knowledge base

The new knowledge layer is isolated under `.research/knowledge/`. YAML is canonical; paper notes are stored in `paper.md`. Existing experiment runs, simulator, dashboard, `research archive`, Markdown export and static-site export retain their existing formats.

## Commands

```bash
research papers import papers.csv
research knowledge add entity.yaml
research knowledge check
research ideas list --person person-ivan
research search "random walk graph"
research context "Graph Mamba sequence generation"
research proposal list
research proposal show proposal-001
research proposal accept proposal-001
research archive --person person-ivan --recipient person-ivan
research exchange export --person person-ivan --recipient person-ivan
research exchange import exchange.zip --dry-run
research exchange import exchange.zip
```

CSV mapping is a YAML mapping from canonical field names to CSV headers. Unknown columns are preserved in `extra`. Re-importing the same paper is idempotent.

`research archive --person ...` creates a targeted bundle of knowledge and experiments; without filters the legacy `research archive` command keeps its original experiment-only format.

Private records are excluded by default. Applicability to a person or project does not override visibility. `--include-private` is explicit opt-in.

Research Exchange creates one ZIP with a manifest, SHA-256 checksums, knowledge records and an experiment archive generated through the existing `ResearchSnapshot` and `ArchiveAdapter`. Import verifies the bundle first. New entities are added, identical records are skipped, and conflicting versions become proposals. Existing records are never silently overwritten; deletions are not propagated. `--dry-run` is read-only.

## Current limitations

Search is deterministic lexical retrieval with relation expansion; embeddings and Whoosh are not required and are not yet integrated. PDF/Telegram ingestion, provider-specific adapters, dispatch/replay of queued LLM requests, structured extraction and advanced schema migrations remain separate stages. The current queue persists and exposes requests for inspection/retry but does not dispatch them automatically. No external LLM is called automatically.

## LLM configuration and queue

```bash
research llm configure --provider deepseek --base-url https://api.deepseek.com/v1 --model <model-id>
research llm status
research llm queue
research llm retry llm-request-001
research llm cancel llm-request-001
```

The key is entered through a hidden prompt, not a command-line argument. Project `llm.yaml` stores only endpoint/model settings; the key is kept separately in `~/.config/remgu/keys.yaml` with Unix mode `0600`. This release provides configuration storage, a persistent queue and a basic OpenAI-compatible HTTP adapter. Automatic queue dispatch and `research extract` are not yet enabled.

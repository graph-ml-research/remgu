# Changelog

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

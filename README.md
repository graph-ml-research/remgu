# ReMgu

**English** | [Русский](README.ru.md)

**ReMgu helps make ML experiments traceable and reproducible.** It connects a research question to a run, its parameters, metrics and diagnostic examples, then lets you record a conclusion and the next step. Research data lives in ordinary `.research/` files — no separate tracking server or database is required.

## Try it in five minutes

Requires Python 3.10 or newer.

Install ReMgu into the current Python environment:

```bash
pip install remgu
```

Or install the `research` command into an isolated environment with [pipx](https://pipx.pypa.io/):

```bash
pipx install remgu
```

Change to the directory you want to use as your research workspace and create a run:

```bash
research new \
  --hypothesis "Increasing hidden_dim improves NDCG@20" \
  --motivation-type new
```

The command prints the run ID and creates `.research/` in the current directory. Record results from your training code:

```python
from remgu import Experiment

experiment = Experiment("my-experiment")
with experiment.run() as run:
    run.log_params({"hidden_dim": 512, "learning_rate": 1e-3})

    # Run model training and evaluation here.
    run.log_metric("ndcg_at_20", 0.428, step=1)
    run.collect({"example_id": "item-104", "score": 0.12})
```

After reviewing the result, record your interpretation with the actual run ID:

```bash
research finish RUN_ID \
  --conclusion "Validation NDCG@20 improved" \
  --next-step "Repeat the experiment with three random seeds"
```

A ready-to-run CLI scenario is available in [`examples/getting_started/quickstart.sh`](examples/getting_started/quickstart.sh). The minimal Python API example is `python examples/hello_remgu.py` from the repository root.

## Main workflows

| Goal | Command line | Python API | Guide |
|---|---|---|---|
| Track an ML experiment | `research new` → `research finish` | `Experiment`, `Run` | [CLI](docs/en/cli.md) · [Python API](docs/en/python-api.md) |
| Add and analyze a paper | `research add URL` → `research extract PAPER_ID` | `ResearchMaterialManager`, `ExtractionService` | [Knowledge base](docs/en/knowledge.md) · [Research Discovery](docs/en/research-discovery.md) |
| Review a proposal and accept knowledge | `research proposal show` → `research proposal accept` | `ProposalManager` | [Knowledge base](docs/en/knowledge.md) |
| Match concepts and review candidates | `research match PROPOSAL_ID` → `research match-review ...` | `ResearchMatcher` | [Knowledge base](docs/en/knowledge.md) |
| Find related publications | `research literature PAPER_ID` | `LocalLiteratureRanker` | [Knowledge base](docs/en/knowledge.md) |
| Browse and review research | `research show` | `ResearchUIServer`, `ProposalManager`, `HypothesisManager` | [CLI](docs/en/cli.md) |
| Inspect LLM usage | `research llm usage` | `LLMRequestQueue` | [CLI](docs/en/cli.md) |
| Run a controlled simulation | `research simulation run` | `SimulationRunner` | [Simulation](docs/en/simulation.md) |

## What ReMgu provides

### Core

- **Experiment and run lifecycle** — hypothesis, motivation, execution status and research review.
- **Research records** — parameters, metrics and diagnostic examples.
- **File-based storage** — readable YAML, CSV and JSONL in `.research/`.
- **Consistency checks and snapshots** — analyze records without changing source data.

### Additional modules

- **Simulation and visualization** — controlled graph experiments, HTML reports and a local live dashboard.
- **Research Discovery** — papers, notes and discussions; scientific-source search; draft replies.
- **Knowledge base** — ontology, LLM-assisted extraction, proposals and expert review.
- **Publishing results** — archives, Markdown reports and static sites.

These modules extend the core functionality. Ordinary ML experiment tracking does not require the simulator or Research Discovery.

## How it works

```text
research question
       |
   hypothesis
       |
      run ---- parameters, metrics, diagnostic examples
       |
 execution result
       |
 conclusion + next step
       |
 new hypothesis
```

ReMgu complements your existing training code; it does not replace an ML framework. Files in `.research/` can be inspected and versioned with your project. Execution status and scientific interpretation are separate: a program finishing successfully does not, by itself, mean the result is meaningful.

## Documentation

Choose the guide for the task you want to complete:

| Guide | What it covers |
|---|---|
| [CLI workflows](docs/en/cli.md) | Create, inspect, resume and review runs; export data; Research UI |
| [Python API](docs/en/python-api.md) | Integrate ReMgu into training code |
| [Examples](docs/en/examples.md) | Step-by-step CLI and Python scenarios, motivation and expected results |
| [Data format](docs/en/data-format.md) | YAML, CSV and JSONL files on disk |
| [Consistency checks](docs/en/consistency-check.md) | Find incomplete and contradictory records |
| [Research Snapshot](docs/en/research-snapshot.md) | Build a derived view of the workspace |
| [Simulation](docs/en/simulation.md) | Controlled experiments, reports and dashboard |
| [Research Discovery](docs/en/research-discovery.md) | Papers, notes, discussions and draft replies |
| [Advanced Research Discovery](docs/en/research-discovery-advanced.md) | Datasets, OpenReview, citations and search evaluation |
| [Knowledge base](docs/en/knowledge.md) | Ontology, LLM extraction, proposals and expert review |
| [Research archive](docs/en/archive.md) | Create a portable ZIP archive |
| [Markdown export](docs/en/markdown-export.md) | Generate a standalone Markdown report |
| [Static site export](docs/en/static-site.md) | Publish a static HTML view |
| [Architecture](docs/en/architecture.md) | Components, boundaries and design principles |

Command overview: `research --help`. Options for a specific command: `research COMMAND --help`.

## Examples

- [`quickstart.sh`](examples/getting_started/quickstart.sh) — CLI scenario that creates a research run.
- [`hello_remgu.py`](examples/hello_remgu.py) — minimal Python API example.
- [`research_review_demo.sh`](examples/research_review_demo.sh) — add a paper, run one-pass analysis, review a proposal and open the UI.
- [`critical_bridge_experiment.py`](examples/critical_bridge_experiment.py) — simulation example.

## Project

ReMgu is an independent research software project. It was originally created to support student research at the Laboratory of Open Information Technologies, Faculty of Computational Mathematics and Cybernetics, Lomonosov Moscow State University.

Copyright 2026 Mstislav Maslennikov. Licensed under the [Apache License 2.0](LICENSE).

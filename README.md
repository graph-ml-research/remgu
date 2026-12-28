# ReMgu

[English](README.md) | [Русский](README.ru.md)

**ReMgu helps make ML research experiments traceable and reproducible.** It connects a research question to a run, its parameters, metrics and diagnostic examples, then records what was learned and what to try next. Research data is stored as ordinary files in `.research/`—no tracking server or database is required.

## Try it in five minutes

ReMgu requires Python 3.10 or newer.

Install it into the current Python environment:

```bash
pip install remgu
```

Or install the `research` command in an isolated environment with [pipx](https://pipx.pypa.io):

```bash
pipx install remgu
```

From the directory you want to use as your research workspace, create a run:

```bash
research new \
  --hypothesis "A larger hidden dimension improves NDCG@20" \
  --motivation-type new
```

The command prints the run ID and creates `.research/` in the current directory. Record results from your training code:

```python
from remgu import Experiment

experiment = Experiment("my-experiment")
with experiment.run() as run:
    run.log_params({"hidden_dim": 512, "learning_rate": 1e-3})

    # Run your training and evaluation here.
    run.log_metric("ndcg_at_20", 0.428, step=1)
    run.collect({"example_id": "item-104", "score": 0.12})
```

After inspecting the result, record your interpretation using the actual run ID:

```bash
research finish RUN_ID \
  --conclusion "NDCG@20 improved on the validation set" \
  --next-step "Repeat with three random seeds"
```

For a runnable end-to-end CLI example, see [`examples/quickstart.sh`](examples/quickstart.sh). For a minimal Python example, run `python examples/hello_remgu.py` from the repository root.

## What ReMgu provides

### Core

- **Experiment and run lifecycle** — hypotheses, motivation, execution status and review.
- **Research records** — parameters, metrics and diagnostic examples.
- **File-based storage** — readable YAML, CSV and JSONL files under `.research/`.
- **Consistency checks and snapshots** — inspect research records without changing their source data.

### Optional extensions

- **Simulation and visualization** — controlled graph experiments, HTML reports and a local live dashboard.
- **Research Discovery** — collect papers, notes and discussions; search scholarly sources; prepare reviewable drafts.
- **Knowledge workflows** — an ontology, LLM-assisted extraction, proposals and human review.
- **Publication tools** — research archives, Markdown reports and static sites.

These extensions are additive; you do not need the simulator or Research Discovery to track ordinary ML experiments.

## How it works

```text
research question
       |
   hypothesis
       |
      run  ---- parameters, metrics, diagnostic examples
       |
 execution result
       |
 conclusion + next step
       |
  next hypothesis
```

ReMgu wraps existing training code rather than replacing your ML framework. Files in `.research/` remain inspectable and can be versioned with your project. Execution status and scientific interpretation are recorded separately: a successful process does not automatically mean that its result is meaningful.

## Documentation

Choose a guide for the task you want to perform:

| Guide | What it covers |
|---|---|
| [CLI workflows](docs/en/cli.md) | Create, inspect, resume and review runs; export research data |
| [Python API](docs/en/python-api.md) | Integrate ReMgu into a training script |
| [Data format](docs/en/data-format.md) | On-disk YAML, CSV and JSONL structures |
| [Consistency checks](docs/en/consistency-check.md) | Find incomplete or inconsistent records |
| [Research Snapshot](docs/en/research-snapshot.md) | Build a derived view of the workspace |
| [Simulation](docs/en/simulation.md) | Controlled experiments, reports and dashboard |
| [Research Discovery](docs/en/research-discovery.md) | Papers, notes, discussions and response drafts |
| [Advanced Research Discovery](docs/en/research-discovery-advanced.md) | Datasets, OpenReview, citations and search assessment |
| [Knowledge workflows](docs/en/knowledge.md) | Ontology, LLM extraction, proposals and review |
| [Research archive](docs/en/archive.md) | Create a portable ZIP archive |
| [Markdown export](docs/en/markdown-export.md) | Generate a standalone Markdown report |
| [Static site export](docs/en/static-site.md) | Publish a static HTML view |
| [Architecture](docs/en/architecture.md) | Components, boundaries and design |

For a command overview, run `research --help`; for command-specific options, run `research COMMAND --help`.

## Examples

- [`quickstart.sh`](examples/quickstart.sh) — CLI workflow that creates a research run.
- [`hello_remgu.py`](examples/hello_remgu.py) — minimal Python API example.
- [`critical_bridge_experiment.py`](examples/critical_bridge_experiment.py) — a simulation example.

## Project

ReMgu is developed as an independent research software project and originated in support of student research at the Laboratory of Open Information Technologies, Faculty of Computational Mathematics and Cybernetics, Lomonosov Moscow State University.

Copyright 2026 Mstislav Maslennikov. Licensed under the [Apache License 2.0](LICENSE).

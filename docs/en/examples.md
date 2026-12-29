# Examples

[English](examples.md) | [Русский](../ru/examples.md)

The `examples/` tree contains runnable, focused workflows. This page is the navigation index: executable code stays in `examples/`, while its explanations live here. Run commands from the repository root unless a script says otherwise.

## Before you start

- Python 3.10 or newer is required.
- From a fresh checkout, install ReMgu with `python -m pip install -e .`.
- The default research store is `.research/` in the current working directory. Examples that create records will add files there; use a disposable working directory if you want to keep your main workspace clean.
- The examples use synthetic or explicitly illustrative values. They do not train a real ML model unless you replace the demonstration loop with your own training code.
- External LLMs and publication-search services are not needed for the offline examples. The optional LLM setup uses a local Ollama server.

## Scenario catalogue

| Scenario | Files | What it demonstrates |
|---|---|---|
| Getting started | [`quickstart.sh`](../../examples/getting_started/quickstart.sh), [`hello_remgu.py`](../../examples/getting_started/hello_remgu.py) | Install the checkout, create the first run, and record a short metric series. |
| Experiments | [`run_experiment.sh`](../../examples/experiments/run_experiment.sh), [`experiment_workflow.py`](../../examples/experiments/experiment_workflow.py) | Record a hypothesis, parameters, and metrics by step. |
| Simulation | [`run_simulation.sh`](../../examples/simulation/run_simulation.sh), [`simulation_workflow.py`](../../examples/simulation/simulation_workflow.py), [`critical_bridge_experiment.py`](../../examples/simulation/critical_bridge_experiment.py) | Compare a seeded graph baseline with a bridge-removal intervention; record the intervention in a ReMgu run. |
| Knowledge | [`setup_llm.sh`](../../examples/knowledge/setup_llm.sh), [`manage_ontology.sh`](../../examples/knowledge/manage_ontology.sh), [`knowledge_workflow.py`](../../examples/knowledge/knowledge_workflow.py) | Configure local LLM routing, validate/preview ontology migrations, and create a private idea plus hypothesis. |
| Research discovery | [`manage_papers.sh`](../../examples/research_discovery/manage_papers.sh), [`paper_research_workflow.py`](../../examples/research_discovery/paper_research_workflow.py) | Import a bibliography and register local paper/note materials. |
| Publication | [`create_archive.sh`](../../examples/publication/create_archive.sh), [`archive_results.py`](../../examples/publication/archive_results.py) | Package the current research store into a portable ZIP archive. |

## 1. Getting started

Install ReMgu and run the first example:

```bash
bash examples/getting_started/quickstart.sh
```

Or, after installing the project yourself:

```bash
python examples/getting_started/hello_remgu.py
```

**Expected result:** five illustrative loss values and a completed run under `.research/runs/`. The script writes experiment metadata, parameters, and metrics. It does not need an API key, model, or dataset.

## 2. Experiments

```bash
bash examples/experiments/run_experiment.sh
# Or:
python examples/experiments/experiment_workflow.py
```

The Python workflow opens an `Experiment` with an explicit hypothesis and `Motivation(type="new")`, stores two parameters and logs the validation score for five steps.

**Expected result:** a completed run containing `run.yaml`, `params.yaml`, `metrics.csv`, under `.research/runs/`. The values are deterministic teaching data, not measurements from a trained model.

## 3. Simulation

```bash
bash examples/simulation/run_simulation.sh
```

This workflow builds the fixed ten-node/two-community graph, evaluates a baseline, removes the critical edge `(4, 5)`, evaluates the intervention, and records the intervened result in a ReMgu experiment run.

To print the full structured simulation result without creating a research run:

```bash
python examples/simulation/critical_bridge_experiment.py
```

**Expected result:** with the documented seed and positive source signal, baseline accuracy is 1.0 and post-intervention accuracy is 0.0; the critical-bridge check reports that the endpoints are disconnected. This is a synthetic reachability demonstration, not a trained GNN benchmark. See the [simulation guide](simulation.md).

## 4. Knowledge

Create a private idea and a linked testable hypothesis:

```bash
python examples/knowledge/knowledge_workflow.py
```

The script writes YAML records below `.research/knowledge/`. The generated IDs are printed so you can inspect them with the CLI.

Validate the knowledge workspace and preview schema migrations:

```bash
bash examples/knowledge/manage_ontology.sh
```

The migration command is preview-only here; it does not apply changes. To configure optional local LLM support for extraction, install and start Ollama, pull a model, then run:

```bash
ollama pull llama3.2
bash examples/knowledge/setup_llm.sh
```

The script configures the local Ollama provider. It does not send private materials to a hosted service or store an API key. LLM extraction itself is a separate, human-reviewed workflow; see the [knowledge guide](knowledge.md).

## 5. Research discovery

Create local demonstration records without making a network request:

```bash
python examples/research_discovery/paper_research_workflow.py
```

The sample paper metadata is explicitly illustrative, not a real bibliographic citation. The paper and note are stored as private materials.

To import your own bibliography export:

```bash
bash examples/research_discovery/manage_papers.sh ./references.bib
```

BibTeX and RIS exports are supported. The importer registers or matches records in `.research/discovery/`; inspect imported metadata before citing it. Search and DOI resolution are separate optional network workflows. See the [Research Discovery guide](research-discovery.md).

## 6. Publication

Create a demonstration run and archive the research store:

```bash
python examples/publication/archive_results.py
```

Or archive the current store without creating another run:

```bash
bash examples/publication/create_archive.sh
```

**Expected result:** a self-contained ZIP with a README, Markdown report, research metadata, and known run artifacts. The archive operation reads the research store and does not modify it. Existing output files are not overwritten. Original datasets, graph objects, and model checkpoints are not copied. See the [archive guide](archive.md).

## Adding a new example

- Keep each example focused on one workflow and runnable from the repository root.
- Put executable files in the relevant `examples/<scenario>/` directory.
- Include a short module docstring or shell header with purpose, requirements, run command, and expected result.
- State whether the example writes files, modifies existing data, or only prints output.
- Update this page and its Russian counterpart together.
- Link to the relevant guide instead of duplicating the full CLI/API reference.

There is intentionally no README in each scenario directory: this bilingual catalogue is the single navigation point for all examples.

## 7. End-to-end paper review

Set `DEEPSEEK_API_KEY` in the environment and pass a public article URL:

```bash
DEEPSEEK_API_KEY=... bash examples/research_review_demo.sh https://example.org/paper.pdf
```

The script checks the CLI and Python installation, configures the DeepSeek provider using the environment key, registers the article, runs one paper extraction, prints the proposal for inspection, and opens the local Research UI. It does not accept the proposal automatically. The URL in the script comment (`http://127.0.0.1:8765/`) is an example; the server prints the actual address. The provider may incur API charges. Use an article URL you are permitted to process and review its visibility before sending it to an external provider.

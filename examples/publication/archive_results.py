"""Create a small run, then package the research workspace as a ZIP archive.

Run from the repository root:
    python examples/publication/archive_results.py

The archive is written to research-archive.zip. Remove that file before
running the example again.
"""
import subprocess

from remgu import Experiment, Motivation

with Experiment("publication-example").run(
    hypothesis="A completed run can be included in a research archive.",
    motivation=Motivation(type="new"),
) as run:
    run.log_params({"example": "publication"})
    run.log_metric("validation_score", 0.75, step=1)

print(f"Created run: {run.path}")
subprocess.run(["research", "archive", "--output", "research-archive.zip"], check=True)

"""Record parameters and validation metrics for a small example experiment.

Run from the repository root:
    python examples/experiments/experiment_workflow.py

The values are illustrative; no model is trained.
The completed run is saved under .research/runs/.
"""
from remgu import Experiment, Motivation

with Experiment("example-experiment").run(
    hypothesis="The illustrative validation score improves over five steps.",
    motivation=Motivation(type="new"),
) as run:
    run.log_params({"method": "baseline", "learning_rate": 0.01})
    for step, score in enumerate([0.61, 0.66, 0.70, 0.73, 0.76], start=1):
        run.log_metric("validation_score", score, step=step)
        print(f"step {step}: validation_score={score:.2f}")

print(f"Saved run: {run.path}")

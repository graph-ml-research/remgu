"""Compare a graph simulation before and after removing its critical bridge.

Run from the repository root:
    python examples/simulation/simulation_workflow.py

The graph is generated locally. Results are printed and the intervention
result is saved as a ReMgu run under .research/runs/.
"""
from remgu import (
    CriticalBridgeCheck,
    Experiment,
    Motivation,
    PredictionAccuracyCheck,
    RemoveEdgeOperator,
    ResearchRunAdapter,
    SimulationConfig,
    SimulationExperiment,
    SimulationRunner,
)

config = SimulationConfig(
    experiment_id="student-critical-bridge",
    hypothesis="Removing the bridge disconnects the source from the target nodes.",
    seed=4,
    community_sizes=(5, 5),
    edge_probability=0.0,
    critical_bridge=True,
    source_node=9,
    target_nodes=(0, 1, 2, 3, 4),
)
simulation = SimulationExperiment(
    config,
    SimulationRunner(checks=[PredictionAccuracyCheck(), CriticalBridgeCheck()]),
)

baseline = simulation.run()
intervention = simulation.run([RemoveEdgeOperator((4, 5))])

print("Before removing the bridge:", baseline.metrics)
print("After removing the bridge:", intervention.metrics)

with Experiment("student-graph-simulation").run(
    hypothesis=config.hypothesis,
    motivation=Motivation(type="new"),
) as run:
    ResearchRunAdapter().record(run, intervention)

print(f"Saved intervention run: {run.path}")

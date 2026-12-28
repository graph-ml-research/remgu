# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Run the ten-node critical-bridge example and print both results as JSON.

Run from the repository root:
    python examples/simulation/critical_bridge_experiment.py
"""
import json

from remgu import (
    CriticalBridgeCheck,
    PredictionAccuracyCheck,
    RemoveEdgeOperator,
    SimulationConfig,
    SimulationExperiment,
    SimulationRunner,
)

config = SimulationConfig(
    experiment_id="critical-bridge-10-nodes",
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

print(json.dumps({
    "baseline": simulation.run().to_dict(),
    "after_bridge_removal": simulation.run([RemoveEdgeOperator((4, 5))]).to_dict(),
}, ensure_ascii=False, indent=2))

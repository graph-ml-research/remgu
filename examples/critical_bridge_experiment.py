# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Run the exact ten-node critical-bridge experiment reported in the paper."""
from __future__ import annotations

import json

from remgu import (
    CriticalBridgeCheck,
    PredictionAccuracyCheck,
    RemoveEdgeOperator,
    SimulationConfig,
    SimulationExperiment,
    SimulationRunner,
)


class CriticalBridgeExperiment:
    """Execute and serialize the fixed-seed ten-node bridge intervention."""

    def run(self) -> dict[str, object]:
        """Run baseline and intervention on independently generated identical worlds."""
        config = SimulationConfig(
            experiment_id="critical-bridge-10-nodes",
            hypothesis=(
                "Removing the only inter-community bridge makes the positive "
                "source signal unreachable from all target nodes."
            ),
            seed=4,
            community_sizes=(5, 5),
            edge_probability=0.0,
            critical_bridge=True,
            source_node=9,
            target_nodes=(0, 1, 2, 3, 4),
        )
        runner = SimulationRunner(
            checks=[PredictionAccuracyCheck(), CriticalBridgeCheck()]
        )
        experiment = SimulationExperiment(config, runner)
        baseline = experiment.run()
        intervened = experiment.run([RemoveEdgeOperator((4, 5))])
        return {
            "experiment": "critical-bridge-10-nodes",
            "config": config.to_dict(),
            "intervention": {"operator": "RemoveEdgeOperator", "edge": [4, 5]},
            "baseline": baseline.to_dict(),
            "intervened": intervened.to_dict(),
        }

    def main(self) -> None:
        """Print the complete experiment record as UTF-8 JSON."""
        print(json.dumps(self.run(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    CriticalBridgeExperiment().main()

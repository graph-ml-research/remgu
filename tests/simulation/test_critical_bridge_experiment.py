# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Integration tests for the exact critical-bridge paper experiment."""
import unittest

from examples.critical_bridge_experiment import CriticalBridgeExperiment


class TestCriticalBridgeExperiment(unittest.TestCase):
    """Verify the complete fixed-seed experiment and its reproducibility."""

    def test_paper_scenario_has_expected_graph_and_effect(self):
        result = CriticalBridgeExperiment().run()

        self.assertEqual(result["config"]["seed"], 4)
        self.assertEqual(result["config"]["community_sizes"], (5, 5))
        self.assertEqual(result["config"]["edge_probability"], 0.0)
        self.assertEqual(result["config"]["source_node"], 9)
        self.assertEqual(result["config"]["target_nodes"], (0, 1, 2, 3, 4))
        self.assertEqual(result["intervention"]["edge"], [4, 5])

        baseline = result["baseline"]
        intervened = result["intervened"]
        self.assertEqual(baseline["status"], "completed")
        self.assertEqual(intervened["status"], "completed")
        self.assertEqual(len(baseline["world"]["adjacency"]), 10)
        self.assertEqual(baseline["world"]["critical_bridge"], [4, 5])
        self.assertEqual(baseline["task"]["source_node"], 9)
        self.assertEqual(baseline["task"]["target_nodes"], [0, 1, 2, 3, 4])

        self.assertEqual(baseline["metrics"]["correct"], 5)
        self.assertEqual(baseline["metrics"]["count"], 5)
        self.assertEqual(baseline["metrics"]["accuracy"], 1.0)
        self.assertEqual(intervened["metrics"]["correct"], 0)
        self.assertEqual(intervened["metrics"]["count"], 5)
        self.assertEqual(intervened["metrics"]["accuracy"], 0.0)

        self.assertEqual(baseline["checks"][0]["status"], "evaluated")
        self.assertEqual(baseline["checks"][1]["status"], "failed")
        self.assertTrue(baseline["checks"][1]["metrics"]["endpoints_connected"])
        self.assertEqual(intervened["checks"][0]["status"], "evaluated")
        self.assertEqual(intervened["checks"][1]["status"], "passed")
        self.assertFalse(intervened["checks"][1]["metrics"]["endpoints_connected"])

    def test_fixed_seed_reproduces_graph_labels_predictions_and_metrics(self):
        first = CriticalBridgeExperiment().run()
        second = CriticalBridgeExperiment().run()

        for run_name in ("baseline", "intervened"):
            for field in ("config", "world", "task", "predictions", "metrics", "checks", "status"):
                self.assertEqual(first[run_name][field], second[run_name][field])


if __name__ == "__main__":
    unittest.main()

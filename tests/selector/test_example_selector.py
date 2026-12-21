# Copyright 2026 Mstislav Maslennikov
# SPDX-License-Identifier: Apache-2.0
"""Tests for example selector composition and run persistence."""

import tempfile
import unittest
from pathlib import Path

from remgu.experiment import Experiment
from remgu.example import TopKSelector
from remgu.example.example_selector import ExampleSelector


class TestExampleSelector(unittest.TestCase):
    def test_multi_selector_merges_reasons_without_duplicate_examples(self):
        lowest = TopKSelector(k=2, key=lambda r: r["score"], largest=False, name="lowest_score")
        regression = TopKSelector(k=2, key=lambda r: r["regression"], name="largest_regression")
        selectors = ExampleSelector([lowest, regression])

        records = [
            {"example_id": "a", "score": 0.1, "regression": 0.2},
            {"example_id": "b", "score": 0.9, "regression": 0.8},
            {"example_id": "c", "score": 0.2, "regression": 0.9},
        ]
        for record in records:
            selectors.consider(record)

        result = {r["example_id"]: r for r in selectors.records()}
        self.assertEqual(set(result), {"a", "b", "c"})
        self.assertEqual(result["a"]["selection"]["reasons"], ["lowest_score"])
        self.assertEqual(result["b"]["selection"]["reasons"], ["largest_regression"])
        self.assertEqual(result["c"]["selection"]["reasons"], ["lowest_score", "largest_regression"])
        self.assertEqual(result["c"]["selection"]["scores"], {"lowest_score": 0.2, "largest_regression": 0.9})

    def test_selected_records_can_be_written_to_run(self):
        with tempfile.TemporaryDirectory() as directory:
            experiment = Experiment("graph-mamba", Path(directory) / ".research")
            selector = TopKSelector(k=2, key=lambda r: r["error"])
            selector.consider({"example_id": "a", "error": 0.1})
            selector.consider({"example_id": "b", "error": 0.9})
            selector.consider({"example_id": "c", "error": 0.4})

            with experiment.run("H1", {"type": "new"}) as run:
                for record in selector.records():
                    run.collect(record)

            lines = (run.path / "samples.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(lines, [
                '{"example_id":"b","error":0.9}',
                '{"example_id":"c","error":0.4}',
            ])

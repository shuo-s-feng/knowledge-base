"""Evaluation runner for retrieval routing accuracy against golden queries."""

from pathlib import Path

import pytest
import yaml

from apps.retrieval.modes import RetrievalMode
from apps.retrieval.services.planner import RetrievalPlanner

GOLDEN_PATH = Path(__file__).parent / "golden_queries.yaml"


@pytest.mark.eval
def test_routing_accuracy():
    with open(GOLDEN_PATH) as f:
        data = yaml.safe_load(f)

    planner = RetrievalPlanner()
    correct = 0
    total = len(data["queries"])

    for case in data["queries"]:
        result = planner.choose(case["query"])
        expected = RetrievalMode(case["expected_mode"])
        if result.mode == expected:
            correct += 1
        else:
            print(f"MISMATCH: '{case['query']}' expected={expected.value} got={result.mode.value}")

    accuracy = correct / total
    print(f"\nRouting accuracy: {correct}/{total} = {accuracy:.0%}")
    assert accuracy >= 0.8, f"Routing accuracy {accuracy:.0%} below 80% threshold"

"""Deterministic evaluation fixtures for the local portfolio prototype.

These are regression checks of known synthetic cases, not real-world ML accuracy.
They do not query or change any persistent incident database.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from .fixtures import create_scenario
from .rules import correlate
from .copilot import retrieve

CASES = Path(__file__).with_name("evaluation_cases.json")


def run_evaluation():
    fixtures = json.loads(CASES.read_text(encoding="utf-8"))
    results = []
    start = datetime(2026, 1, 1, 9, tzinfo=timezone.utc)
    for case in fixtures:
        events = create_scenario(case["scenario"], start, case["id"], unique_asset=False)
        actual = correlate(events)
        first = actual[0] if actual else None
        checks = {
            "incident_count": len(actual) == case["expected_count"],
            "family": (first["family"] if first else None) == case["expected_family"],
            "score": (first["score"] if first else None) == case["expected_score"],
            "severity": (first["severity"] if first else None) == case["expected_severity"],
        }
        if first:
            evidence = retrieve(first["family"], "human review evidence")
            checks["relevant_runbook"] = bool(evidence and evidence[0]["family"] == first["family"])
        else:
            checks["relevant_runbook"] = True
        results.append({
            "id": case["id"], "scenario": case["scenario"], "checks": checks,
            "passed": all(checks.values()), "expected_score": case["expected_score"],
            "actual_score": first["score"] if first else None,
            "expected_severity": case["expected_severity"], "actual_severity": first["severity"] if first else None,
            "expected_count": case["expected_count"], "actual_count": len(actual),
        })
    return {"cases": results, "passed": sum(r["passed"] for r in results), "total": len(results),
            "note": "Known synthetic regression fixtures; these outcomes are not production detection accuracy or real threat likelihood."}

import argparse
import asyncio

from evals.runner import load_cases, run_suite


def args(*, split="all", critic="both"):
    return argparse.Namespace(
        split=split,
        critic=critic,
        embedding_provider="deterministic",
        output=None,
    )


def test_suite_has_frozen_split_and_source_mix():
    cases = [case for _, case in load_cases()]
    assert len(cases) == 12
    assert sum(case["split"] == "development" for case in cases) == 6
    assert sum(case["split"] == "holdout" for case in cases) == 6
    assert sum(case["data_kind"] == "synthetic" for case in cases) == 8
    assert sum(case["data_kind"] == "public" for case in cases) == 4
    assert all(case["provenance"]["source"] for case in cases)


def test_all_offline_cases_pass():
    report = asyncio.run(run_suite(args()))
    assert report["summary"] == {
        "total": 12,
        "passed": 12,
        "failed": 0,
        "pass_rate": 1.0,
        "synthetic": 8,
        "public": 4,
        "duration_ms": report["summary"]["duration_ms"],
    }


def test_holdout_can_run_with_critic_disabled():
    report = asyncio.run(run_suite(args(split="holdout", critic="off")))
    assert report["summary"]["total"] == 6
    assert report["summary"]["failed"] == 0
    comparison = next(
        item for item in report["results"]
        if item["task"] == "critic_comparison"
    )
    assert comparison["observed"]["off"]["accepted_count"] == 0

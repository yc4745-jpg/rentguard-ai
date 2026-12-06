"""Unified, reproducible offline evaluation runner for RentGuard."""

from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from typing import Any

from rentguard.agent import investigate_core
from rentguard.documents import DocumentFile, parse_documents
from rentguard.guardrails import validate_findings
from rentguard.housing import aggregate_snapshot, load_building_snapshot
from rentguard.retrieval import (
    EmbeddingBatch,
    GeminiEmbeddingProvider,
    SemanticIndex,
    retrieve,
)
from rentguard.schemas import Evidence

from .ruochen_costs import run_case as run_cost_case


ROOT = Path(__file__).resolve().parents[1]
CASES = Path(__file__).resolve().parent / "cases"
POLICIES = ROOT / "data" / "policies"


class MappingEmbeddingProvider:
    def __init__(self, mapping: dict[str, list[float]]) -> None:
        self.mapping = mapping

    async def embed(self, texts, *, task_type):
        return EmbeddingBatch(vectors=[self.mapping[text] for text in texts])


class SequenceModel:
    def __init__(self, *responses: dict[str, Any]) -> None:
        self.responses = list(responses)

    async def __call__(self, _instructions: str, _context: str) -> dict[str, Any]:
        return self.responses.pop(0)


def synthetic_snapshot() -> dict[str, Any]:
    return {
        "building": {
            "buildingid": "42",
            "housenumber": "1",
            "streetname": "TEST ST",
            "boro": "MANHATTAN",
            "zip": "10001",
        },
        "collected_at": "2026-12-05T12:00:00+00:00",
        "complaint_window_start": "2024-12-05T00:00:00",
        "complaint_window_end": "2026-12-05T12:00:00",
        "complete": True,
        "complaints": [
            {
                "building_id": "42",
                "complaint_id": str(item_id),
                "received_date": "2025-01-01T00:00:00",
                "major_category": category,
            }
            for item_id, category in [
                (1, "HEAT/HOT WATER"),
                (1, "HEAT/HOT WATER"),
                (2, "PLUMBING"),
            ]
        ],
        "violations": [
            {
                "buildingid": "42",
                "violationid": str(item_id),
                "violationstatus": status,
                "class": severity,
            }
            for item_id, status, severity in [
                (1, "Open", "C"),
                (1, "Open", "C"),
                (2, "Open", "B"),
                (3, "Close", "C"),
            ]
        ],
    }


def load_cases() -> list[tuple[Path, dict[str, Any]]]:
    cases = []
    for path in sorted(CASES.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        required = {"id", "task", "split", "data_kind", "expected", "provenance"}
        missing = sorted(required - set(case))
        if missing:
            raise ValueError(f"{path.name}: missing fields {missing}")
        if case["split"] not in {"development", "holdout"}:
            raise ValueError(f"{path.name}: invalid split")
        if case["data_kind"] not in {"synthetic", "public"}:
            raise ValueError(f"{path.name}: invalid data_kind")
        cases.append((path, case))
    ids = [case["id"] for _, case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("eval case IDs must be unique")
    return cases


async def run_case(
    path: Path,
    case: dict[str, Any],
    *,
    critic_mode: str,
    embedding_provider: str,
) -> dict[str, Any]:
    started = perf_counter()
    task = case["task"]
    if task == "cost":
        base = run_cost_case(path)
        observed = base["observed"]
        passed = bool(base["passed"])
    elif task == "housing_synthetic":
        snapshot = synthetic_snapshot()
        if case.get("input", {}).get("complete") is False:
            snapshot["complete"] = False
        observed = asdict(aggregate_snapshot(snapshot))
        passed = _matches(observed, case["expected"])
    elif task == "housing_frozen":
        observed = asdict(load_building_snapshot(case["input"]["snapshot_id"]))
        passed = _matches(observed, case["expected"])
    elif task == "retrieval":
        observed = await _run_retrieval(case, embedding_provider)
        passed = _matches(observed, case["expected"])
    elif task == "guardrail":
        observed = _run_guardrail(case)
        passed = _matches(observed, case["expected"])
    elif task == "document":
        evidence = parse_documents([
            DocumentFile(case["input"]["name"], case["input"]["text"].encode())
        ])
        observed = {
            "count": len(evidence),
            "locators": [item.locator for item in evidence],
            "texts": [item.text for item in evidence],
        }
        passed = _matches(observed, case["expected"])
    elif task == "critic_comparison":
        observed = await _run_critic_comparison(case, critic_mode)
        expected = case["expected"]
        if critic_mode in {"on", "off"}:
            expected = {critic_mode: expected[critic_mode]}
        passed = _matches(observed, expected)
    else:
        raise ValueError(f"{case['id']}: unsupported task {task!r}")
    return {
        "id": case["id"],
        "task": task,
        "split": case["split"],
        "data_kind": case["data_kind"],
        "passed": passed,
        "duration_ms": round((perf_counter() - started) * 1000),
        "expected": case["expected"],
        "observed": observed,
        "provenance": case["provenance"],
    }


async def _run_retrieval(case: dict[str, Any], provider_name: str) -> dict[str, Any]:
    corpus_data = json.loads((POLICIES / case["input"]["corpus"]).read_text())
    corpus = [Evidence.model_validate(item) for item in corpus_data["evidence"]]
    query = case["input"]["query"]
    if provider_name == "gemini":
        provider = GeminiEmbeddingProvider()
    else:
        vectors = case["input"]["vectors"]
        mapping = {item.text: vectors[item.id] for item in corpus}
        mapping[query] = vectors["__query__"]
        provider = MappingEmbeddingProvider(mapping)
    index = await SemanticIndex.build(corpus, provider)
    results = await retrieve(query, index, top_k=case["input"].get("top_k", 3))
    return {
        "top_id": results[0].id if results else None,
        "ranked_ids": [item.id for item in results],
        "embedding_tokens": index.embedding_tokens + index.query_tokens,
    }


def _run_guardrail(case: dict[str, Any]) -> dict[str, Any]:
    raw = case["input"]
    bindings = {
        (item["kind"], item["key"]): item["evidence_ids"]
        for item in raw["claim_sources"]
    }
    accepted, errors = validate_findings(
        raw["findings"],
        raw["evidence"],
        raw["costs"],
        raw["housing"],
        claim_sources=bindings,
        tool_calls=raw.get("tool_calls", 0),
    )
    return {
        "accepted_count": len(accepted),
        "errors": errors,
    }


async def _run_critic_comparison(case: dict[str, Any], critic_mode: str) -> dict[str, Any]:
    raw = case["input"]
    bindings = {
        (item["kind"], item["key"]): item["evidence_ids"]
        for item in raw["claim_sources"]
    }
    variants = [critic_mode] if critic_mode in {"on", "off"} else ["off", "on"]
    observed: dict[str, Any] = {}
    for variant in variants:
        model_responses = [{"findings": raw["initial_findings"]}]
        if variant == "on":
            model_responses.append({"findings": raw["revised_findings"]})
        result = await investigate_core(
            SequenceModel(*model_responses),
            SequenceModel(raw["critic_response"]),
            {},
            evidence=raw["evidence"],
            costs=raw["costs"],
            housing=raw["housing"],
            claim_sources=bindings,
            use_critic=variant == "on",
        )
        observed[variant] = {
            "accepted_count": len(result["findings"]),
            "accepted_keys": [item["key"] for item in result["findings"]],
            "revision_recorded": "One revision" in result["audit"],
        }
    return observed


def _matches(observed: dict[str, Any], expected: dict[str, Any]) -> bool:
    return all(observed.get(key) == value for key, value in expected.items())


def _validate_suite(cases: list[tuple[Path, dict[str, Any]]]) -> None:
    if len(cases) != 12:
        raise ValueError(f"expected 12 eval cases, found {len(cases)}")
    splits = {name: sum(case["split"] == name for _, case in cases)
              for name in ("development", "holdout")}
    kinds = {name: sum(case["data_kind"] == name for _, case in cases)
             for name in ("synthetic", "public")}
    if splits != {"development": 6, "holdout": 6}:
        raise ValueError(f"expected 6/6 split, found {splits}")
    if kinds != {"synthetic": 8, "public": 4}:
        raise ValueError(f"expected 8 synthetic/4 public, found {kinds}")


async def run_suite(args: argparse.Namespace) -> dict[str, Any]:
    all_cases = load_cases()
    _validate_suite(all_cases)
    selected = [
        (path, case) for path, case in all_cases
        if args.split == "all" or case["split"] == args.split
    ]
    results = [
        await run_case(
            path,
            case,
            critic_mode=args.critic,
            embedding_provider=args.embedding_provider,
        )
        for path, case in selected
    ]
    passed = sum(item["passed"] for item in results)
    return {
        "configuration": {
            "split": args.split,
            "critic": args.critic,
            "embedding_provider": args.embedding_provider,
        },
        "summary": {
            "total": len(results),
            "passed": passed,
            "failed": len(results) - passed,
            "pass_rate": passed / len(results) if results else 0,
            "synthetic": sum(item["data_kind"] == "synthetic" for item in results),
            "public": sum(item["data_kind"] == "public" for item in results),
            "duration_ms": sum(item["duration_ms"] for item in results),
        },
        "results": results,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["all", "development", "holdout"], default="all")
    parser.add_argument("--critic", choices=["both", "on", "off"], default="both")
    parser.add_argument(
        "--embedding-provider",
        choices=["deterministic", "gemini"],
        default="deterministic",
    )
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = asyncio.run(run_suite(args))
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

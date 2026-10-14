#!/usr/bin/env python3
"""Validate repeated CPU timing logs with explicit backend/count contracts."""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class SummaryError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    key: str
    backend: str
    cycles: int


def parse_model(text: str) -> ModelSpec:
    fields = text.split(":")
    if len(fields) != 3:
        raise SummaryError(f"invalid --model {text!r}; expected KEY:BACKEND:CYCLES")
    key, backend, raw_cycles = fields
    if not key or not backend or not key.replace("_", "").replace("-", "").isalnum():
        raise SummaryError(f"invalid --model identity {text!r}")
    try:
        cycles = int(raw_cycles)
    except ValueError as exc:
        raise SummaryError(f"invalid cycle count in --model {text!r}") from exc
    if cycles <= 0:
        raise SummaryError(f"cycle count must be positive in --model {text!r}")
    return ModelSpec(key, backend, cycles)


def parse_result(path: Path) -> dict[str, Any]:
    result_line = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("RESULT "):
            result_line = line
    if result_line is None:
        raise SummaryError(f"{path}: missing RESULT line")
    fields: dict[str, str] = {}
    for token in result_line.removeprefix("RESULT ").split():
        if "=" not in token:
            raise SummaryError(f"{path}: malformed RESULT token {token!r}")
        key, value = token.split("=", 1)
        fields[key] = value
    required = (
        "backend",
        "cycles",
        "commits",
        "seconds",
        "cycles_per_second",
        "instructions_per_second",
    )
    missing = [field for field in required if field not in fields]
    if missing:
        raise SummaryError(f"{path}: missing RESULT fields {missing}")
    return {
        "backend": fields["backend"],
        "cycles": int(fields["cycles"]),
        "commits": int(fields["commits"]),
        "seconds": float(fields["seconds"]),
        "cycles_per_second": float(fields["cycles_per_second"]),
        "instructions_per_second": float(fields["instructions_per_second"]),
    }


def summarize(
    log_dir: Path,
    specs: list[ModelSpec],
    repeats: int,
    expected_commits: int,
    reference: str,
) -> dict[str, Any]:
    if repeats <= 0 or expected_commits <= 0:
        raise SummaryError("repeats and expected commits must be positive")
    if len(specs) < 2 or len({spec.key for spec in specs}) != len(specs):
        raise SummaryError("at least two unique model specs are required")
    if reference not in {spec.key for spec in specs}:
        raise SummaryError(f"unknown reference model {reference!r}")

    result: dict[str, Any] = {
        "status": "pass",
        "repeats": repeats,
        "expected_commits": expected_commits,
        "reference": reference,
        "models": {},
        "ratios": {},
    }
    for spec in specs:
        rows = [
            parse_result(log_dir / f"{spec.key}_{trial}.log")
            for trial in range(1, repeats + 1)
        ]
        for trial, row in enumerate(rows, 1):
            if row["backend"] != spec.backend:
                raise SummaryError(
                    f"{spec.key} trial {trial}: backend={row['backend']!r} "
                    f"expected={spec.backend!r}"
                )
            if row["cycles"] != spec.cycles or row["commits"] != expected_commits:
                raise SummaryError(
                    f"{spec.key} trial {trial}: cycles/commits="
                    f"{row['cycles']}/{row['commits']} expected="
                    f"{spec.cycles}/{expected_commits}"
                )
            if (
                row["seconds"] < 0
                or row["cycles_per_second"] <= 0
                or row["instructions_per_second"] <= 0
            ):
                raise SummaryError(f"{spec.key} trial {trial}: non-positive timing")
        result["models"][spec.key] = {
            "backend": spec.backend,
            "cycles": spec.cycles,
            "commits": expected_commits,
            "cycles_per_instruction": spec.cycles / expected_commits,
            "seconds_median": statistics.median(row["seconds"] for row in rows),
            "cycles_per_second_median": statistics.median(
                row["cycles_per_second"] for row in rows
            ),
            "cycles_per_second_min": min(row["cycles_per_second"] for row in rows),
            "cycles_per_second_max": max(row["cycles_per_second"] for row in rows),
            "instructions_per_second_median": statistics.median(
                row["instructions_per_second"] for row in rows
            ),
            "instructions_per_second_min": min(
                row["instructions_per_second"] for row in rows
            ),
            "instructions_per_second_max": max(
                row["instructions_per_second"] for row in rows
            ),
            "trials": rows,
        }

    reference_row = result["models"][reference]
    for spec in specs:
        if spec.key == reference:
            continue
        row = result["models"][spec.key]
        result["ratios"][f"{spec.key}_vs_{reference}"] = {
            "cycle_count": row["cycles"] / reference_row["cycles"],
            "cycles_per_second": (
                row["cycles_per_second_median"]
                / reference_row["cycles_per_second_median"]
            ),
            "same_workload_speedup": (
                row["instructions_per_second_median"]
                / reference_row["instructions_per_second_median"]
            ),
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("--model", action="append", required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--expected-commits", type=int, required=True)
    parser.add_argument("--reference", required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        specs = [parse_model(text) for text in args.model]
        summary = summarize(
            args.log_dir,
            specs,
            args.repeats,
            args.expected_commits,
            args.reference,
        )
    except (OSError, ValueError, SummaryError) as exc:
        parser.error(str(exc))
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    ratios = " ".join(
        f"{name}={row['same_workload_speedup']:.3f}x"
        for name, row in summary["ratios"].items()
    )
    print(f"CPU PERFORMANCE MATRIX PASS {ratios}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

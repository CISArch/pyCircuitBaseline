#!/usr/bin/env python3
"""Validate and summarize generated/Verilator/handwritten Ibex trials."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any


class SummaryError(RuntimeError):
    pass


BACKENDS = {
    "generated_cpp": "cpp",
    "generated_verilator": "verilog",
    "handwritten_cpp": "handwritten-cpp",
}


def _parse_result(path: Path) -> dict[str, Any]:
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
    row = {
        "backend": fields["backend"],
        "cycles": int(fields["cycles"]),
        "commits": int(fields["commits"]),
        "seconds": float(fields["seconds"]),
        "cycles_per_second": float(fields["cycles_per_second"]),
        "instructions_per_second": float(fields["instructions_per_second"]),
    }
    if any(row[field] <= 0 for field in ("seconds", "cycles_per_second", "instructions_per_second")):
        raise SummaryError(f"{path}: timing fields must be positive")
    return row


def _median(rows: list[dict[str, Any]], field: str) -> float:
    return float(statistics.median(float(row[field]) for row in rows))


def summarize(log_dir: Path, iterations: int, repeats: int) -> dict[str, Any]:
    if iterations <= 0 or repeats <= 0:
        raise SummaryError("iterations and repeats must be positive")
    expected_cycles = 30 * iterations + 29
    expected_commits = 9 * iterations + 12
    result: dict[str, Any] = {
        "status": "pass",
        "iterations": iterations,
        "repeats": repeats,
        "expected_cycles": expected_cycles,
        "expected_commits": expected_commits,
        "backends": {},
    }

    for key, backend_name in BACKENDS.items():
        rows = [
            _parse_result(log_dir / f"{key}_{trial}.log")
            for trial in range(1, repeats + 1)
        ]
        for trial, row in enumerate(rows, 1):
            if row["backend"] != backend_name:
                raise SummaryError(
                    f"{key} trial {trial}: backend={row['backend']!r} "
                    f"expected={backend_name!r}"
                )
            if row["cycles"] != expected_cycles:
                raise SummaryError(
                    f"{key} trial {trial}: cycles={row['cycles']} "
                    f"expected={expected_cycles}"
                )
            if row["commits"] != expected_commits:
                raise SummaryError(
                    f"{key} trial {trial}: commits={row['commits']} "
                    f"expected={expected_commits}"
                )
        result["backends"][key] = {
            "cycles": expected_cycles,
            "commits": expected_commits,
            "cycles_per_instruction": expected_cycles / expected_commits,
            "seconds_median": _median(rows, "seconds"),
            "cycles_per_second_median": _median(rows, "cycles_per_second"),
            "cycles_per_second_min": min(row["cycles_per_second"] for row in rows),
            "cycles_per_second_max": max(row["cycles_per_second"] for row in rows),
            "instructions_per_second_median": _median(rows, "instructions_per_second"),
            "instructions_per_second_min": min(
                row["instructions_per_second"] for row in rows
            ),
            "instructions_per_second_max": max(
                row["instructions_per_second"] for row in rows
            ),
            "trials": rows,
        }

    generated = result["backends"]["generated_cpp"]
    verilator = result["backends"]["generated_verilator"]
    handwritten = result["backends"]["handwritten_cpp"]
    result["ratios"] = {
        "generated_verilator_vs_generated_cpp": (
            verilator["cycles_per_second_median"]
            / generated["cycles_per_second_median"]
        ),
        "handwritten_vs_generated_cpp": (
            handwritten["cycles_per_second_median"]
            / generated["cycles_per_second_median"]
        ),
        "handwritten_vs_generated_verilator": (
            handwritten["cycles_per_second_median"]
            / verilator["cycles_per_second_median"]
        ),
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = summarize(args.log_dir, args.iterations, args.repeats)
    except (OSError, ValueError, SummaryError) as exc:
        parser.error(str(exc))
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    ratios = summary["ratios"]
    print(
        "HANDWRITTEN IBEX PERFORMANCE PASS "
        f"iterations={summary['iterations']} repeats={summary['repeats']} "
        f"handwritten_vs_generated_cpp={ratios['handwritten_vs_generated_cpp']:.3f}x "
        "handwritten_vs_generated_verilator="
        f"{ratios['handwritten_vs_generated_verilator']:.3f}x"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

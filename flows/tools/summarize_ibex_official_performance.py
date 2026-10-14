#!/usr/bin/env python3
"""Validate and summarize three-backend official-Ibex performance trials."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any


class SummaryError(RuntimeError):
    pass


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
    return {
        "backend": fields["backend"],
        "cycles": int(fields["cycles"]),
        "commits": int(fields["commits"]),
        "seconds": float(fields["seconds"]),
        "cycles_per_second": float(fields["cycles_per_second"]),
        "instructions_per_second": float(fields["instructions_per_second"]),
        **({"signature": int(fields["signature"])} if "signature" in fields else {}),
        **({"mcycle": int(fields["mcycle"])} if "mcycle" in fields else {}),
    }


def _median(rows: list[dict[str, Any]], field: str) -> float:
    return float(statistics.median(float(row[field]) for row in rows))


def summarize(
    log_dir: Path, iterations: int, repeats: int, profile: str = "small"
) -> dict[str, Any]:
    if iterations <= 0 or repeats <= 0:
        raise SummaryError("iterations and repeats must be positive")
    if profile == "small":
        pyc_cycles = 30 * iterations + 29
        official_cycles = 15 * iterations + 18
        official_backend = "official-ibex-verilator"
    elif profile == "maxperf":
        pyc_cycles = 28 * iterations + 30
        official_cycles = 11 * iterations + 18
        official_backend = "official-ibex-maxperf-verilator"
    else:
        raise SummaryError(f"unsupported official Ibex profile: {profile}")
    backends_expected = {
        "pyc_cpp": "cpp",
        "pyc_verilator": "verilog",
        "official_verilator": official_backend,
    }
    expected_commits = 9 * iterations + 12
    expected_cycles = {
        "pyc_cpp": pyc_cycles,
        "pyc_verilator": pyc_cycles,
        "official_verilator": official_cycles,
    }
    result: dict[str, Any] = {
        "status": "pass",
        "profile": profile,
        "iterations": iterations,
        "repeats": repeats,
        "expected_commits": expected_commits,
        "backends": {},
    }

    for key, backend_name in backends_expected.items():
        rows = [
            _parse_result(log_dir / f"{key}_{trial}.log")
            for trial in range(1, repeats + 1)
        ]
        for trial, row in enumerate(rows, 1):
            if row["backend"] != backend_name:
                raise SummaryError(
                    f"{key} trial {trial}: backend={row['backend']!r} expected={backend_name!r}"
                )
            if row["cycles"] != expected_cycles[key]:
                raise SummaryError(
                    f"{key} trial {trial}: cycles={row['cycles']} "
                    f"expected={expected_cycles[key]}"
                )
            if row["commits"] != expected_commits:
                raise SummaryError(
                    f"{key} trial {trial}: commits={row['commits']} "
                    f"expected={expected_commits}"
                )
            if key == "official_verilator" and row.get("signature") != 42:
                raise SummaryError(
                    f"{key} trial {trial}: signature={row.get('signature')} expected=42"
                )
        result["backends"][key] = {
            "cycles": expected_cycles[key],
            "commits": expected_commits,
            "cycles_per_instruction": expected_cycles[key] / expected_commits,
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

    backends = result["backends"]
    cpp = backends["pyc_cpp"]
    pyc_v = backends["pyc_verilator"]
    official = backends["official_verilator"]
    result["ratios"] = {
        "pyc_to_official_cycle_count": cpp["cycles"] / official["cycles"],
        "pyc_verilator_vs_pyc_cpp_cycles_per_second": (
            pyc_v["cycles_per_second_median"] / cpp["cycles_per_second_median"]
        ),
        "official_vs_pyc_cpp_cycles_per_second": (
            official["cycles_per_second_median"] / cpp["cycles_per_second_median"]
        ),
        "official_vs_pyc_verilator_cycles_per_second": (
            official["cycles_per_second_median"] / pyc_v["cycles_per_second_median"]
        ),
        "official_vs_pyc_cpp_same_workload_speedup": (
            official["instructions_per_second_median"]
            / cpp["instructions_per_second_median"]
        ),
        "official_vs_pyc_verilator_same_workload_speedup": (
            official["instructions_per_second_median"]
            / pyc_v["instructions_per_second_median"]
        ),
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--profile", choices=("small", "maxperf"), default="small")
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = summarize(
            args.log_dir, args.iterations, args.repeats, args.profile
        )
    except (OSError, ValueError, SummaryError) as exc:
        parser.error(str(exc))
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    ratios = summary["ratios"]
    print(
        "OFFICIAL IBEX PERFORMANCE PASS "
        f"iterations={summary['iterations']} repeats={summary['repeats']} "
        "official_vs_pyc_cpp="
        f"{ratios['official_vs_pyc_cpp_same_workload_speedup']:.3f}x "
        "official_vs_pyc_verilator="
        f"{ratios['official_vs_pyc_verilator_same_workload_speedup']:.3f}x"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

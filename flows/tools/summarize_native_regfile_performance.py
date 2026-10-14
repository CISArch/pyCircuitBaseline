#!/usr/bin/env python3
"""Validate and summarize native XiangShan register-file C++ trials."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any


class SummaryError(RuntimeError):
    pass


MODELS = ("generated", "handwritten")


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
    required = ("model", "cycles", "seconds", "cycles_per_second", "checksum")
    missing = [field for field in required if field not in fields]
    if missing:
        raise SummaryError(f"{path}: missing RESULT fields {missing}")

    try:
        row = {
            "model": fields["model"],
            "cycles": int(fields["cycles"]),
            "seconds": float(fields["seconds"]),
            "cycles_per_second": float(fields["cycles_per_second"]),
            "checksum": int(fields["checksum"], 0),
        }
    except ValueError as exc:
        raise SummaryError(f"{path}: invalid numeric RESULT field: {exc}") from exc
    if row["cycles"] <= 0:
        raise SummaryError(f"{path}: cycles must be positive")
    if row["seconds"] <= 0 or row["cycles_per_second"] <= 0:
        raise SummaryError(f"{path}: timing fields must be positive")
    return row


def summarize(
    log_dir: Path,
    *,
    cycles: int,
    repeats: int,
    minimum_ratio: float,
) -> dict[str, Any]:
    if cycles <= 0 or repeats <= 0:
        raise SummaryError("cycles and repeats must be positive")
    if minimum_ratio <= 0:
        raise SummaryError("minimum ratio must be positive")

    summary: dict[str, Any] = {
        "status": "pass",
        "cycles_per_trial": cycles,
        "repeats": repeats,
        "minimum_ratio": minimum_ratio,
        "models": {},
    }
    checksums: set[int] = set()
    for model in MODELS:
        rows = [
            _parse_result(log_dir / f"{model}_{trial}.log")
            for trial in range(1, repeats + 1)
        ]
        for trial, row in enumerate(rows, 1):
            if row["model"] != model:
                raise SummaryError(
                    f"{model} trial {trial}: model={row['model']!r} expected={model!r}"
                )
            if row["cycles"] != cycles:
                raise SummaryError(
                    f"{model} trial {trial}: cycles={row['cycles']} expected={cycles}"
                )
            checksums.add(row["checksum"])
        rates = [float(row["cycles_per_second"]) for row in rows]
        seconds = [float(row["seconds"]) for row in rows]
        summary["models"][model] = {
            "cycles": cycles,
            "checksum": f"0x{rows[0]['checksum']:x}",
            "seconds_median": float(statistics.median(seconds)),
            "cycles_per_second_median": float(statistics.median(rates)),
            "cycles_per_second_min": min(rates),
            "cycles_per_second_max": max(rates),
            "trials": rows,
        }

    if len(checksums) != 1:
        rendered = ", ".join(f"0x{value:x}" for value in sorted(checksums))
        raise SummaryError(f"generated/handwritten checksum drift: {rendered}")

    generated = summary["models"]["generated"]
    handwritten = summary["models"]["handwritten"]
    median_ratio = (
        handwritten["cycles_per_second_median"] / generated["cycles_per_second_median"]
    )
    guarded_ratio = (
        handwritten["cycles_per_second_min"] / generated["cycles_per_second_max"]
    )
    summary["checksum"] = next(iter(summary["models"].values()))["checksum"]
    summary["ratios"] = {
        "handwritten_vs_generated_median": median_ratio,
        "handwritten_min_vs_generated_max": guarded_ratio,
    }
    if guarded_ratio < minimum_ratio:
        raise SummaryError(
            "guarded handwritten/generated ratio "
            f"{guarded_ratio:.3f}x is below minimum {minimum_ratio:.3f}x"
        )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log-dir", type=Path, required=True)
    parser.add_argument("--cycles", type=int, required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--minimum-ratio", type=float, default=10.0)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = summarize(
            args.log_dir,
            cycles=args.cycles,
            repeats=args.repeats,
            minimum_ratio=args.minimum_ratio,
        )
    except (OSError, SummaryError) as exc:
        parser.error(str(exc))

    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    ratios = summary["ratios"]
    print(  # noqa: T201
        "NATIVE REGFILE PERFORMANCE PASS "
        f"cycles={summary['cycles_per_trial']} repeats={summary['repeats']} "
        "handwritten_vs_generated_median="
        f"{ratios['handwritten_vs_generated_median']:.3f}x "
        "guarded_ratio="
        f"{ratios['handwritten_min_vs_generated_max']:.3f}x"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

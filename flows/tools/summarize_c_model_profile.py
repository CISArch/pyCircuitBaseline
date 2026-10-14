#!/usr/bin/env python3
"""Validate perf-stat C-model samples and decompose generated/handwritten gaps."""

from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProfileError(RuntimeError):
    pass


_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_HOTSPOT_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)%.*?\[\.\]\s+(.+?)\s*$")


@dataclass(frozen=True)
class SampleSpec:
    key: str
    identity_field: str
    identity_value: str


@dataclass(frozen=True)
class PairSpec:
    key: str
    generated: str
    handwritten: str


def _valid_key(value: str) -> bool:
    return bool(value and _KEY_RE.fullmatch(value))


def parse_sample_spec(text: str) -> SampleSpec:
    fields = text.split(":")
    if len(fields) != 3 or not all(_valid_key(field) for field in fields):
        raise ProfileError(
            f"invalid --sample {text!r}; expected KEY:IDENTITY_FIELD:IDENTITY_VALUE"
        )
    return SampleSpec(*fields)


def parse_pair_spec(text: str) -> PairSpec:
    fields = text.split(":")
    if len(fields) != 3 or not all(_valid_key(field) for field in fields):
        raise ProfileError(
            f"invalid --pair {text!r}; expected KEY:GENERATED_KEY:HANDWRITTEN_KEY"
        )
    return PairSpec(*fields)


def _parse_result(path: Path) -> dict[str, Any]:
    result_line = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("RESULT "):
            result_line = line
    if result_line is None:
        raise ProfileError(f"{path}: missing RESULT line")

    fields: dict[str, str] = {}
    for token in result_line.removeprefix("RESULT ").split():
        if "=" not in token:
            raise ProfileError(f"{path}: malformed RESULT token {token!r}")
        key, value = token.split("=", 1)
        fields[key] = value
    required = ("cycles", "seconds", "cycles_per_second")
    missing = [field for field in required if field not in fields]
    if missing:
        raise ProfileError(f"{path}: missing RESULT fields {missing}")
    try:
        result: dict[str, Any] = {
            "cycles": int(fields["cycles"]),
            "seconds": float(fields["seconds"]),
            "cycles_per_second": float(fields["cycles_per_second"]),
        }
        if "commits" in fields:
            result["commits"] = int(fields["commits"])
        if "instructions_per_second" in fields:
            result["instructions_per_second"] = float(fields["instructions_per_second"])
    except ValueError as exc:
        raise ProfileError(f"{path}: invalid numeric RESULT field: {exc}") from exc
    result["identity"] = fields
    if any(
        not math.isfinite(float(result[field])) or float(result[field]) <= 0
        for field in required
    ):
        raise ProfileError(f"{path}: RESULT timing fields must be finite and positive")
    expected_rate = result["cycles"] / result["seconds"]
    if not math.isclose(result["cycles_per_second"], expected_rate, rel_tol=0.015):
        raise ProfileError(
            f"{path}: cycles_per_second is inconsistent with cycles/seconds"
        )
    return result


def _parse_perf_csv(
    path: Path, *, require_core_events: bool = True
) -> dict[str, dict[str, float]]:
    events: dict[str, dict[str, float]] = {}
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line or line.startswith("#"):
            continue
        fields = line.split(";")
        if len(fields) < 3:
            raise ProfileError(f"{path}:{line_number}: malformed perf CSV row")
        raw_value = fields[0].strip()
        event = fields[2].strip().removesuffix(":u")
        if not event:
            continue
        if raw_value.startswith("<"):
            raise ProfileError(f"{path}:{line_number}: event {event!r} was not counted")
        try:
            value = float(raw_value.replace(",", ""))
            running_percent = (
                float(fields[4]) if len(fields) > 4 and fields[4].strip() else 100.0
            )
        except ValueError as exc:
            raise ProfileError(
                f"{path}:{line_number}: invalid perf numeric field"
            ) from exc
        if (
            not math.isfinite(value)
            or value < 0
            or (require_core_events and value == 0)
        ):
            raise ProfileError(f"{path}:{line_number}: invalid event {event!r}")
        events[event] = {
            "value": value,
            "running_percent": running_percent,
        }
    if require_core_events:
        required = (
            "task-clock",
            "cycles",
            "instructions",
            "branches",
            "branch-misses",
        )
        missing = [event for event in required if event not in events]
        if missing:
            raise ProfileError(f"{path}: missing perf events {missing}")
    elif not events:
        raise ProfileError(f"{path}: no perf events")
    return events


def _parse_hotspots(path: Path) -> dict[str, Any]:
    categories = {
        "combinational_percent": 0.0,
        "tick_compute_percent": 0.0,
        "tick_commit_percent": 0.0,
        "harness_or_other_percent": 0.0,
    }
    top_symbols: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _HOTSPOT_RE.match(line)
        if match is None:
            continue
        percent = float(match.group(1))
        symbol = match.group(2)
        top_symbols.append({"percent": percent, "symbol": symbol})
        if "::tick_compute" in symbol:
            category = "tick_compute_percent"
        elif "::tick_commit" in symbol:
            category = "tick_commit_percent"
        elif "pyc::gen::" in symbol and (
            "::eval" in symbol or symbol.endswith("::comb")
        ):
            category = "combinational_percent"
        else:
            category = "harness_or_other_percent"
        categories[category] += percent
    if not top_symbols:
        raise ProfileError(f"{path}: no perf-report symbol rows")
    return {
        **{key: round(value, 3) for key, value in categories.items()},
        "reported_percent": round(sum(row["percent"] for row in top_symbols), 3),
        "top_symbols": top_symbols[:12],
    }


def _event_value(events: dict[str, dict[str, float]], key: str) -> float:
    return float(events[key]["value"])


def _summarize_sample(profile_dir: Path, spec: SampleSpec) -> dict[str, Any]:
    exit_path = profile_dir / f"{spec.key}.exit_code"
    try:
        exit_code = int(exit_path.read_text(encoding="utf-8").strip())
    except ValueError as exc:
        raise ProfileError(f"{exit_path}: invalid exit code") from exc
    if exit_code != 0:
        raise ProfileError(f"{spec.key}: profiled command exited with {exit_code}")

    result = _parse_result(profile_dir / f"{spec.key}.result.log")
    identity = result.pop("identity")
    actual_identity = identity.get(spec.identity_field)
    if actual_identity != spec.identity_value:
        raise ProfileError(
            f"{spec.key}: {spec.identity_field}={actual_identity!r} "
            f"expected={spec.identity_value!r}"
        )
    events = _parse_perf_csv(profile_dir / f"{spec.key}.perf.csv")
    cache_path = profile_dir / f"{spec.key}.cache.perf.csv"
    if cache_path.exists():
        cache_events = _parse_perf_csv(cache_path, require_core_events=False)
        duplicate_events = set(events) & set(cache_events)
        if duplicate_events:
            raise ProfileError(
                f"{cache_path}: duplicate perf events {sorted(duplicate_events)}"
            )
        events.update(cache_events)
    task_seconds = _event_value(events, "task-clock") / 1000.0
    profiled_time_ratio = task_seconds / float(result["seconds"])
    if not 0.90 <= profiled_time_ratio <= 1.10:
        raise ProfileError(
            f"{spec.key}: perf task time / benchmark time {profiled_time_ratio:.3f} "
            "is outside [0.90, 1.10]"
        )

    model_cycles = float(result["cycles"])
    cpu_cycles = _event_value(events, "cycles")
    instructions = _event_value(events, "instructions")
    branches = _event_value(events, "branches")
    branch_misses = _event_value(events, "branch-misses")
    normalized = {
        "task_clock_seconds": task_seconds,
        "profiled_time_ratio": profiled_time_ratio,
        "host_clock_ghz": cpu_cycles / (task_seconds * 1.0e9),
        "host_ipc": instructions / cpu_cycles,
        "host_cpi": cpu_cycles / instructions,
        "host_instructions_per_model_cycle": instructions / model_cycles,
        "host_branches_per_model_cycle": branches / model_cycles,
        "host_branch_misses_per_model_cycle": branch_misses / model_cycles,
        "host_branch_miss_rate": branch_misses / branches,
    }
    cache_events = (
        "L1-dcache-loads",
        "L1-dcache-load-misses",
        "L1-icache-load-misses",
        "LLC-loads",
        "LLC-load-misses",
        "iTLB-load-misses",
    )
    for event in cache_events:
        if event in events:
            normalized[f"{event}_per_model_cycle"] = (
                _event_value(events, event) / model_cycles
            )

    sample: dict[str, Any] = {
        "identity_field": spec.identity_field,
        "identity_value": spec.identity_value,
        "result": result,
        "perf_events": events,
        "normalized": normalized,
    }
    hotspot_path = profile_dir / f"{spec.key}_hotspot.report.txt"
    if hotspot_path.exists():
        sample["hotspots"] = _parse_hotspots(hotspot_path)
    return sample


def _summarize_pair(
    spec: PairSpec, samples: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    try:
        generated = samples[spec.generated]
        handwritten = samples[spec.handwritten]
    except KeyError as exc:
        raise ProfileError(f"{spec.key}: unknown sample {exc.args[0]!r}") from exc

    generated_result = generated["result"]
    handwritten_result = handwritten["result"]
    if "commits" in generated_result or "commits" in handwritten_result:
        if "commits" not in generated_result or "commits" not in handwritten_result:
            raise ProfileError(f"{spec.key}: only one side reports commits")
        generated_cpi = generated_result["cycles"] / generated_result["commits"]
        handwritten_cpi = handwritten_result["cycles"] / handwritten_result["commits"]
        if not math.isclose(generated_cpi, handwritten_cpi, rel_tol=0.002):
            raise ProfileError(
                f"{spec.key}: guest cycles/commit differs across the profiled workload"
            )

    generated_norm = generated["normalized"]
    handwritten_norm = handwritten["normalized"]
    runtime_speedup = (
        handwritten_result["cycles_per_second"] / generated_result["cycles_per_second"]
    )
    instruction_work_ratio = (
        generated_norm["host_instructions_per_model_cycle"]
        / handwritten_norm["host_instructions_per_model_cycle"]
    )
    host_cpi_penalty = generated_norm["host_cpi"] / handwritten_norm["host_cpi"]
    frequency_factor = (
        handwritten_norm["host_clock_ghz"] / generated_norm["host_clock_ghz"]
    )
    counter_prediction = instruction_work_ratio * host_cpi_penalty * frequency_factor
    residual = runtime_speedup / counter_prediction
    if not 0.85 <= residual <= 1.15:
        raise ProfileError(
            f"{spec.key}: counter decomposition residual {residual:.3f} "
            "is outside [0.85, 1.15]"
        )
    return {
        "generated": spec.generated,
        "handwritten": spec.handwritten,
        "runtime_speedup": runtime_speedup,
        "host_instruction_work_ratio": instruction_work_ratio,
        "host_cpi_penalty": host_cpi_penalty,
        "host_frequency_factor": frequency_factor,
        "counter_predicted_speedup": counter_prediction,
        "prediction_residual": residual,
    }


def summarize(
    profile_dir: Path,
    sample_specs: list[SampleSpec],
    pair_specs: list[PairSpec],
) -> dict[str, Any]:
    if len(sample_specs) < 2 or len({spec.key for spec in sample_specs}) != len(
        sample_specs
    ):
        raise ProfileError("at least two unique sample specs are required")
    if not pair_specs or len({spec.key for spec in pair_specs}) != len(pair_specs):
        raise ProfileError("at least one unique pair spec is required")
    samples = {spec.key: _summarize_sample(profile_dir, spec) for spec in sample_specs}
    pairs = {spec.key: _summarize_pair(spec, samples) for spec in pair_specs}
    result: dict[str, Any] = {
        "status": "pass",
        "samples": samples,
        "pairs": pairs,
    }
    native = pairs.get("native_regfile")
    if native is not None:
        result["native_regfile_relative_gap"] = {
            key: native["runtime_speedup"] / row["runtime_speedup"]
            for key, row in pairs.items()
            if key != "native_regfile"
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile-dir", type=Path, required=True)
    parser.add_argument("--sample", action="append", required=True)
    parser.add_argument("--pair", action="append", required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    try:
        summary = summarize(
            args.profile_dir,
            [parse_sample_spec(text) for text in args.sample],
            [parse_pair_spec(text) for text in args.pair],
        )
    except (OSError, ProfileError) as exc:
        parser.error(str(exc))
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    args.summary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    rendered = " ".join(
        f"{key}={row['runtime_speedup']:.3f}x" for key, row in summary["pairs"].items()
    )
    print(f"C MODEL PROFILE PASS {rendered}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

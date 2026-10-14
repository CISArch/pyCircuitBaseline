#!/usr/bin/env python3
"""Verify the deterministic Ibex perf_mix workload for a pipeline profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


class VerificationError(RuntimeError):
    pass


def _load_commits(path: Path) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "start":
                continue
            if "cycle" not in record or "order" not in record or "insn" not in record:
                raise VerificationError(f"{path}:{line_number}: malformed commit record")
            commits.append(record)
    if not commits:
        raise VerificationError(f"{path}: no commit records")
    return commits


def expected_counts(iterations: int, profile: str = "small") -> tuple[int, int, int, int]:
    if iterations <= 0:
        raise VerificationError("iterations must be positive")
    commits = 9 * iterations + 12
    if profile == "small":
        cycles = 30 * iterations + 29
    elif profile == "maxperf":
        cycles = 28 * iterations + 30
    elif profile == "cv32e40p":
        cycles = 28 * iterations + 31
    else:
        raise VerificationError(f"unsupported CPU performance profile: {profile}")
    multiply_instructions = iterations
    memory_instructions = 2 * iterations + 2
    return commits, cycles, multiply_instructions, memory_instructions


def verify(path: Path, iterations: int, profile: str = "small") -> dict[str, Any]:
    commits = _load_commits(path)
    expected_commits, expected_cycles, expected_m, expected_memory = expected_counts(
        iterations, profile
    )
    actual_cycles = int(commits[-1]["cycle"])
    m_count = 0
    memory_count = 0
    for index, record in enumerate(commits):
        if int(record["order"]) != index:
            raise VerificationError(
                f"record {index}: order={record['order']}, expected contiguous order {index}"
            )
        insn = int(record["insn"])
        if (insn & 0x7F) == 0x33 and ((insn >> 25) & 0x7F) == 1:
            m_count += 1
        if bool(record.get("mem_valid")):
            memory_count += 1
    problems = []
    if len(commits) != expected_commits:
        problems.append(f"commits={len(commits)} expected={expected_commits}")
    if actual_cycles != expected_cycles:
        problems.append(f"final_cycle={actual_cycles} expected={expected_cycles}")
    if m_count != expected_m:
        problems.append(f"M instructions={m_count} expected={expected_m}")
    if memory_count != expected_memory:
        problems.append(f"memory instructions={memory_count} expected={expected_memory}")
    if problems:
        raise VerificationError("perf_mix contract mismatch: " + "; ".join(problems))
    return {
        "status": "pass",
        "profile": profile,
        "trace": str(path),
        "iterations": iterations,
        "commits": len(commits),
        "final_cycle": actual_cycles,
        "multiply_instructions": m_count,
        "memory_instructions": memory_count,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument(
        "--profile", choices=("small", "maxperf", "cv32e40p"), default="small"
    )
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(args.trace, args.iterations, args.profile)
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        "PERF_MIX VERIFY PASS "
        f"trace={args.trace} profile={summary['profile']} "
        f"iterations={summary['iterations']} "
        f"commits={summary['commits']} final_cycle={summary['final_cycle']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

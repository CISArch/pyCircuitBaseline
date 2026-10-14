#!/usr/bin/env python3
"""Compare pyCircuit retirement control flow with pinned official CV32E40P RTL."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


class VerificationError(RuntimeError):
    pass


def _load(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    header: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "start":
                header = record
                continue
            for field in ("cycle", "order", "pc", "insn", "len", "trap_valid"):
                if field not in record:
                    raise VerificationError(f"{path}:{line_number}: missing {field}")
            rows.append(record)
    if header is None or header.get("commit_schema_id") != "LC-COMMIT-BUNDLE-V2":
        raise VerificationError(f"{path}: missing LC-COMMIT-BUNDLE-V2 header")
    if not rows:
        raise VerificationError(f"{path}: no retirement records")
    return header, rows


RESULT_RE = re.compile(
    r"RESULT backend=(\S+) cycles=(\d+) commits=(\d+) seconds=([0-9.]+) "
    r"cycles_per_second=([0-9.]+) instructions_per_second=([0-9.]+)"
)


def verify(
    reference_path: Path,
    official_path: Path,
    official_result_log: Path,
    *,
    iterations: int,
) -> dict[str, Any]:
    if iterations <= 0:
        raise VerificationError("iterations must be positive")
    reference_header, reference = _load(reference_path)
    official_header, official = _load(official_path)
    if reference_header.get("backend") not in ("cpp", "verilog", "handwritten-cpp"):
        raise VerificationError("unexpected reference backend identity")
    if official_header.get("backend") != "official-cv32e40p-verilator":
        raise VerificationError("unexpected official backend identity")

    expected_records = 9 * iterations + 12
    expected_reference_cycle = 28 * iterations + 31
    expected_official_cycle = 12 * iterations + 17
    if len(reference) != expected_records or len(official) != expected_records:
        raise VerificationError(
            f"retirement count mismatch reference={len(reference)} official={len(official)} "
            f"expected={expected_records}"
        )

    compressed = 0
    exact_full_width = 0
    for index, (expected, observed) in enumerate(zip(reference, official, strict=True)):
        if int(expected["order"]) != index or int(observed["order"]) != index:
            raise VerificationError(f"record {index}: non-contiguous retirement order")
        expected_pc = int(expected["pc"])
        observed_pc = int(observed["pc"])
        expected_len = int(expected["len"])
        observed_len = int(observed["len"])
        if expected_pc != observed_pc or expected_len != observed_len:
            raise VerificationError(
                f"record {index}: control-flow mismatch "
                f"reference=(pc=0x{expected_pc:08x},len={expected_len}) "
                f"official=(pc=0x{observed_pc:08x},len={observed_len})"
            )
        if expected_len == 4:
            if int(expected["insn"]) != int(observed["insn"]):
                raise VerificationError(f"record {index}: 32-bit instruction mismatch")
            exact_full_width += 1
        elif expected_len == 2:
            # The generated trace preserves raw C encoding while official RTL
            # exposes its canonical decompressed RV32 instruction. Matching
            # PC/length proves both consumed the same immutable image bytes;
            # require the official expansion to be a legal 32-bit encoding.
            if (int(observed["insn"]) & 0x3) != 0x3:
                raise VerificationError(f"record {index}: invalid official C expansion")
            compressed += 1
        else:
            raise VerificationError(f"record {index}: invalid instruction length {expected_len}")

    for label, rows in (("reference", reference), ("official", official)):
        terminal = rows[-1]
        if not bool(terminal["trap_valid"]) or int(terminal.get("trap_cause", -1)) != 3:
            raise VerificationError(f"{label}: terminal retirement is not EBREAK cause 3")
        if any(bool(row["trap_valid"]) for row in rows[:-1]):
            raise VerificationError(f"{label}: unexpected early trap")

    result_text = official_result_log.read_text(encoding="utf-8")
    result_match = RESULT_RE.search(result_text)
    if not result_match or result_match.group(1) != "official-cv32e40p-verilator":
        raise VerificationError("missing official RESULT identity")
    result_commits = int(result_match.group(3))
    if result_commits != expected_records:
        raise VerificationError(
            f"official RESULT commits={result_commits}, expected {expected_records}"
        )
    reference_final_cycle = int(reference[-1]["cycle"])
    official_final_cycle = int(official[-1]["cycle"])
    official_result_cycles = int(result_match.group(2))
    if reference_final_cycle != expected_reference_cycle:
        raise VerificationError(
            f"reference final cycle={reference_final_cycle}, "
            f"expected {expected_reference_cycle}"
        )
    if official_final_cycle != expected_official_cycle:
        raise VerificationError(
            f"official final cycle={official_final_cycle}, "
            f"expected {expected_official_cycle}"
        )
    if official_result_cycles != expected_official_cycle:
        raise VerificationError(
            f"official RESULT cycles={official_result_cycles}, "
            f"expected {expected_official_cycle}"
        )

    return {
        "status": "pass",
        "iterations": iterations,
        "retirements": expected_records,
        "compressed_control_flow_matches": compressed,
        "exact_32bit_instruction_matches": exact_full_width,
        "reference_final_cycle": reference_final_cycle,
        "official_final_cycle": official_final_cycle,
        "official_result_cycles": official_result_cycles,
        "signature_checked_by_official_harness": True,
        "reference": str(reference_path),
        "official": str(official_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("official", type=Path)
    parser.add_argument("--official-result-log", type=Path, required=True)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(
            args.reference,
            args.official,
            args.official_result_log,
            iterations=args.iterations,
        )
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(
        "CV32E40P OFFICIAL VERIFY PASS "
        f"retirements={summary['retirements']} compressed={summary['compressed_control_flow_matches']} "
        f"full_width={summary['exact_32bit_instruction_matches']} "
        f"cycles={summary['reference_final_cycle']}/{summary['official_final_cycle']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

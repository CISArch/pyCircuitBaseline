#!/usr/bin/env python3
"""Compare pyCircuit perf_mix retirement with official lowRISC Ibex RVFI."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


UPSTREAM_COMMIT = "7b5df75a041affe56e8c235260f98a09b3319008"
PC_OFFSET = 0x80


class VerificationError(RuntimeError):
    pass


def _load(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    header: dict[str, Any] | None = None
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "start":
                if header is not None:
                    raise VerificationError(f"{path}:{line_number}: duplicate start record")
                header = record
                continue
            for field in ("cycle", "order", "pc", "insn", "len", "next_pc"):
                if field not in record:
                    raise VerificationError(
                        f"{path}:{line_number}: missing retirement field {field}"
                    )
            records.append(record)
    if header is None:
        raise VerificationError(f"{path}: missing start record")
    if not records:
        raise VerificationError(f"{path}: no retirement records")
    return header, records


def _expect_equal(index: int, field: str, pyc_value: Any, official_value: Any) -> None:
    if pyc_value != official_value:
        raise VerificationError(
            f"record {index} field {field}: pyc={pyc_value!r} "
            f"official={official_value!r}"
        )


def _is_m(instruction: int) -> bool:
    return (instruction & 0x7F) == 0x33 and ((instruction >> 25) & 0x7F) == 1


def verify(
    pyc_path: Path, official_path: Path, iterations: int, profile: str = "small"
) -> dict[str, Any]:
    if iterations <= 0:
        raise VerificationError("iterations must be positive")
    pyc_header, pyc_records = _load(pyc_path)
    official_header, official_records = _load(official_path)

    if pyc_header.get("commit_schema_id") != "LC-COMMIT-BUNDLE-V2":
        raise VerificationError("pyCircuit trace has the wrong commit schema")
    if official_header.get("commit_schema_id") != "RISCV-FORMAL-RVFI-IBEX-V1":
        raise VerificationError("official trace has the wrong RVFI schema")
    if official_header.get("upstream_commit") != UPSTREAM_COMMIT:
        raise VerificationError("official trace has the wrong upstream commit")
    if profile not in ("small", "maxperf"):
        raise VerificationError(f"unsupported official Ibex profile: {profile}")
    if official_header.get("config") != profile:
        raise VerificationError(f"official trace is not the {profile} configuration")
    expected_backend = (
        "official-ibex-verilator"
        if profile == "small"
        else "official-ibex-maxperf-verilator"
    )
    if official_header.get("backend") not in (None, expected_backend):
        raise VerificationError("official trace has the wrong backend identity")
    if int(official_header.get("iterations", -1)) != iterations:
        raise VerificationError("official trace iteration metadata mismatch")

    expected_records = 9 * iterations + 12
    if profile == "small":
        expected_pyc_cycles = 30 * iterations + 29
        expected_official_cycles = 15 * iterations + 18
    else:
        expected_pyc_cycles = 28 * iterations + 30
        expected_official_cycles = 11 * iterations + 18
    for name, records in (("pyCircuit", pyc_records), ("official", official_records)):
        if len(records) != expected_records:
            raise VerificationError(
                f"{name} records={len(records)} expected={expected_records}"
            )
        for index, record in enumerate(records):
            if int(record["order"]) != index:
                raise VerificationError(
                    f"{name} record {index}: order={record['order']} is not contiguous"
                )

    pyc_cycles = int(pyc_records[-1]["cycle"])
    official_cycles = int(official_records[-1]["cycle"])
    if pyc_cycles != expected_pyc_cycles:
        raise VerificationError(
            f"pyCircuit final cycle={pyc_cycles} expected={expected_pyc_cycles}"
        )
    if official_cycles != expected_official_cycles:
        raise VerificationError(
            f"official final cycle={official_cycles} expected={expected_official_cycles}"
        )

    m_count = 0
    memory_count = 0
    for index, (pyc, official) in enumerate(zip(pyc_records, official_records, strict=True)):
        _expect_equal(index, "pc", int(pyc["pc"]) + PC_OFFSET, int(official["pc"]))
        _expect_equal(index, "insn", int(pyc["insn"]), int(official["insn"]))
        _expect_equal(index, "len", int(pyc["len"]), int(official["len"]))

        pyc_trap = bool(pyc.get("trap_valid"))
        official_trap = bool(official.get("trap_valid"))
        _expect_equal(index, "trap_valid", pyc_trap, official_trap)
        if pyc_trap:
            _expect_equal(
                index,
                "trap_cause",
                int(pyc.get("trap_cause", 0)),
                int(official.get("trap_cause", 0)),
            )
        else:
            _expect_equal(
                index,
                "next_pc",
                int(pyc["next_pc"]) + PC_OFFSET,
                int(official["next_pc"]),
            )

        pyc_wb = bool(pyc.get("wb_valid"))
        official_wb = bool(official.get("wb_valid"))
        _expect_equal(index, "wb_valid", pyc_wb, official_wb)
        if pyc_wb:
            _expect_equal(index, "wb_rd", int(pyc["wb_rd"]), int(official["wb_rd"]))
            _expect_equal(
                index, "wb_data", int(pyc["wb_data"]), int(official["wb_data"])
            )

        pyc_mem = bool(pyc.get("mem_valid"))
        official_mem = bool(official.get("mem_valid"))
        _expect_equal(index, "mem_valid", pyc_mem, official_mem)
        if pyc_mem:
            memory_count += 1
            pyc_store = bool(pyc.get("mem_is_store"))
            official_store = bool(official.get("mem_is_store"))
            _expect_equal(index, "mem_is_store", pyc_store, official_store)
            for field in ("mem_addr", "mem_rmask", "mem_wmask"):
                _expect_equal(index, field, int(pyc[field]), int(official[field]))
            payload = "mem_wdata" if pyc_store else "mem_rdata"
            _expect_equal(index, payload, int(pyc[payload]), int(official[payload]))

        if _is_m(int(pyc["insn"])):
            m_count += 1

        raw_order = official.get("rvfi_order_raw")
        if raw_order is not None and int(raw_order) != index + 1:
            raise VerificationError(
                f"official record {index}: raw RVFI order={raw_order} expected={index + 1}"
            )

    expected_memory = 2 * iterations + 2
    if m_count != iterations:
        raise VerificationError(f"M instructions={m_count} expected={iterations}")
    if memory_count != expected_memory:
        raise VerificationError(
            f"memory instructions={memory_count} expected={expected_memory}"
        )

    return {
        "status": "pass",
        "iterations": iterations,
        "records": expected_records,
        "multiply_instructions": m_count,
        "memory_instructions": memory_count,
        "pc_offset": PC_OFFSET,
        "pyc": {"trace": str(pyc_path), "cycles": pyc_cycles},
        "official": {
            "trace": str(official_path),
            "cycles": official_cycles,
            "upstream_commit": UPSTREAM_COMMIT,
            "config": profile,
        },
        "pyc_to_official_cycle_ratio": pyc_cycles / official_cycles,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pyc_trace", type=Path)
    parser.add_argument("official_trace", type=Path)
    parser.add_argument("--iterations", type=int, required=True)
    parser.add_argument("--profile", choices=("small", "maxperf"), default="small")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(
            args.pyc_trace, args.official_trace, args.iterations, args.profile
        )
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(
            json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(
        "OFFICIAL IBEX EQUIVALENCE PASS "
        f"iterations={summary['iterations']} records={summary['records']} "
        f"pyc_cycles={summary['pyc']['cycles']} "
        f"official_cycles={summary['official']['cycles']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

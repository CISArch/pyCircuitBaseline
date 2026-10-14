#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


SCHEMA_ID = "LC-COMMIT-BUNDLE-V2"
ALWAYS_FIELDS = (
    "cycle",
    "order",
    "pc",
    "insn",
    "len",
    "next_pc",
    "wb_valid",
    "mem_valid",
    "trap_valid",
)
WB_FIELDS = ("wb_rd", "wb_data")
MEM_FIELDS = (
    "mem_is_store",
    "mem_addr",
    "mem_wdata",
    "mem_rdata",
    "mem_size",
    "mem_rmask",
    "mem_wmask",
)
TRAP_FIELDS = ("trap_cause",)


@dataclass(frozen=True)
class Trace:
    path: Path
    schema: str
    backend: str
    rows: list[dict[str, Any]]


def _as_int(value: Any) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip().replace("_", ""), 0)
    return int(value)


def load_trace(path: Path) -> Trace:
    header: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, raw in enumerate(stream, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                value = json.loads(raw)
            except json.JSONDecodeError as error:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {error}") from error
            if not isinstance(value, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            if header is None:
                if str(value.get("type", "")).lower() not in {"start", "header", "meta"}:
                    raise ValueError(f"{path}:{line_number}: first record must be a schema header")
                header = value
                continue
            missing = [name for name in ALWAYS_FIELDS if name not in value]
            if _as_int(value.get("wb_valid", 0)):
                missing.extend(name for name in WB_FIELDS if name not in value)
            if _as_int(value.get("mem_valid", 0)):
                missing.extend(name for name in MEM_FIELDS if name not in value)
            if _as_int(value.get("trap_valid", 0)):
                missing.extend(name for name in TRAP_FIELDS if name not in value)
            if missing:
                raise ValueError(f"{path}:{line_number}: missing fields: {', '.join(missing)}")
            rows.append(value)

    if header is None:
        raise ValueError(f"{path}: empty trace")
    schema = str(header.get("commit_schema_id", ""))
    if schema != SCHEMA_ID:
        raise ValueError(f"{path}: expected schema {SCHEMA_ID!r}, got {schema!r}")
    if not rows:
        raise ValueError(f"{path}: trace has no retirement records")

    previous_cycle = -1
    for index, row in enumerate(rows):
        order = _as_int(row["order"])
        cycle = _as_int(row["cycle"])
        if order != index:
            raise ValueError(f"{path}: record {index} has order {order}, expected {index}")
        if cycle <= previous_cycle:
            raise ValueError(f"{path}: cycle is not strictly increasing at record {index}: {cycle}")
        previous_cycle = cycle
    return Trace(
        path=path,
        schema=schema,
        backend=str(header.get("backend", "")),
        rows=rows,
    )


def compared_fields(reference: dict[str, Any], candidate: dict[str, Any]) -> tuple[str, ...]:
    fields = list(ALWAYS_FIELDS)
    if _as_int(reference["wb_valid"]) and _as_int(candidate["wb_valid"]):
        fields.extend(WB_FIELDS)
    if _as_int(reference["mem_valid"]) and _as_int(candidate["mem_valid"]):
        fields.extend(MEM_FIELDS)
    if _as_int(reference["trap_valid"]) and _as_int(candidate["trap_valid"]):
        fields.extend(TRAP_FIELDS)
    return tuple(fields)


def first_mismatch(reference: Trace, candidate: Trace) -> tuple[int, str] | None:
    count = min(len(reference.rows), len(candidate.rows))
    for index in range(count):
        ref = reference.rows[index]
        dut = candidate.rows[index]
        for field in compared_fields(ref, dut):
            if _as_int(ref.get(field, -1)) != _as_int(dut.get(field, -1)):
                return index, field
    if len(reference.rows) != len(candidate.rows):
        return count, "<length>"
    return None


def write_dfx_dump(
    output: Path,
    reference: Trace,
    candidate: Trace,
    index: int,
    field: str,
    *,
    pre: int = 8,
    post: int = 16,
) -> None:
    output.mkdir(parents=True, exist_ok=True)
    begin = max(0, index - pre)
    end = min(max(len(reference.rows), len(candidate.rows)), index + post + 1)
    ref_row = reference.rows[index] if index < len(reference.rows) else {}
    dut_row = candidate.rows[index] if index < len(candidate.rows) else {}
    cycle = _as_int(ref_row.get("cycle", dut_row.get("cycle", 0)))
    mismatch = {
        "commit_schema_id": SCHEMA_ID,
        "mismatch": {
            "index": index,
            "field": field,
            "cycle": cycle,
            "reference": ref_row,
            "candidate": dut_row,
        },
        "context": {"begin_index": begin, "end_index_exclusive": end},
    }
    (output / "mismatch.json").write_text(
        json.dumps(mismatch, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    trace_config = {
        "version": 1,
        "rules": [
            {"instances": ["**"], "ports": ["*"]},
            {"instances": ["**"], "probes": {"families": ["pv"], "at": ["tick", "xfer"]}},
        ],
        "window": {"trigger": {"cycle": cycle}, "pre": pre, "post": post},
        "note": "generated by verify_cpu_equivalence.py",
    }
    (output / "trace_config.json").write_text(
        json.dumps(trace_config, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for name, rows in (
        ("reference.context.jsonl", reference.rows[begin:end]),
        ("candidate.context.jsonl", candidate.rows[begin:end]),
    ):
        with (output / name).open("w", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Strict cycle-and-retirement comparison for CPU baseline backends"
    )
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--dump-dir", type=Path)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--reference-backend")
    parser.add_argument("--candidate-backend")
    args = parser.parse_args()

    try:
        reference = load_trace(args.reference.resolve())
        candidate = load_trace(args.candidate.resolve())
    except (OSError, ValueError) as error:
        print(f"error: {error}")
        return 2

    for role, trace, expected in (
        ("reference", reference, args.reference_backend),
        ("candidate", candidate, args.candidate_backend),
    ):
        if expected is not None and trace.backend != expected:
            print(
                f"error: {role} backend={trace.backend!r}, expected {expected!r}"
            )
            return 2

    mismatch = first_mismatch(reference, candidate)
    summary: dict[str, Any] = {
        "schema": SCHEMA_ID,
        "reference": str(reference.path),
        "candidate": str(candidate.path),
        "reference_backend": reference.backend,
        "candidate_backend": candidate.backend,
        "reference_commits": len(reference.rows),
        "candidate_commits": len(candidate.rows),
        "reference_final_cycle": _as_int(reference.rows[-1]["cycle"]),
        "candidate_final_cycle": _as_int(candidate.rows[-1]["cycle"]),
        "status": "pass" if mismatch is None else "fail",
    }
    if mismatch is not None:
        index, field = mismatch
        summary["mismatch"] = {"index": index, "field": field}
        if args.dump_dir is not None:
            write_dfx_dump(args.dump_dir.resolve(), reference, candidate, index, field)
            summary["dfx_dump"] = str(args.dump_dir.resolve())
        print(f"mismatch: index={index} field={field}")
        result = 1
    else:
        print(
            f"ok: exact cycle/retirement equality ({len(reference.rows)} commits, "
            f"final cycle={reference.rows[-1]['cycle']})"
        )
        result = 0

    if args.summary is not None:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    raise SystemExit(main())

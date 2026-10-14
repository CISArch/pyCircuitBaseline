#!/usr/bin/env python3
"""Check RV32M results and the selected Ibex execution-latency profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


MASK32 = (1 << 32) - 1
MASK64 = (1 << 64) - 1
OP_NAMES = ("mul", "mulh", "mulhsu", "mulhu", "div", "divu", "rem", "remu")


class VerificationError(RuntimeError):
    pass


def _s32(value: int) -> int:
    value &= MASK32
    return value - (1 << 32) if value & (1 << 31) else value


def _trunc_div(dividend: int, divisor: int) -> int:
    quotient = abs(dividend) // abs(divisor)
    return -quotient if (dividend < 0) != (divisor < 0) else quotient


def _result(funct3: int, lhs: int, rhs: int) -> int:
    lhs &= MASK32
    rhs &= MASK32
    if funct3 == 0:
        return (lhs * rhs) & MASK32
    if funct3 == 1:
        return ((_s32(lhs) * _s32(rhs)) & MASK64) >> 32
    if funct3 == 2:
        return ((_s32(lhs) * rhs) & MASK64) >> 32
    if funct3 == 3:
        return ((lhs * rhs) & MASK64) >> 32
    if rhs == 0:
        return MASK32 if funct3 in (4, 5) else lhs
    if funct3 == 4:
        if lhs == 0x80000000 and rhs == MASK32:
            return 0x80000000
        return _trunc_div(_s32(lhs), _s32(rhs)) & MASK32
    if funct3 == 5:
        return (lhs // rhs) & MASK32
    if funct3 == 6:
        if lhs == 0x80000000 and rhs == MASK32:
            return 0
        quotient = _trunc_div(_s32(lhs), _s32(rhs))
        return (_s32(lhs) - quotient * _s32(rhs)) & MASK32
    return (lhs % rhs) & MASK32


def _execution_cycles(funct3: int, rhs: int, profile: str) -> int:
    if profile in ("maxperf", "cv32e40p"):
        if funct3 == 0:
            return 1
        if funct3 in (1, 2, 3):
            return 2
        return 2 if (rhs & MASK32) == 0 else 37
    if funct3 == 0:
        return 3
    if funct3 in (1, 2, 3):
        return 4
    return 2 if (rhs & MASK32) == 0 else 37


def _load_commits(path: Path) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "start":
                continue
            if "cycle" not in record or "insn" not in record:
                raise VerificationError(f"{path}:{line_number}: malformed commit record")
            commits.append(record)
    if not commits:
        raise VerificationError(f"{path}: no commit records")
    return commits


def verify(
    path: Path, *, profile: str = "small", require_complete: bool = False
) -> dict[str, Any]:
    if profile not in ("small", "maxperf", "cv32e40p"):
        raise VerificationError(f"unsupported CPU M profile: {profile}")
    commits = _load_commits(path)
    gpr = [0] * 32
    seen_ops: set[int] = set()
    zero_div_ops: set[int] = set()
    overflow_ops: set[int] = set()
    checked: list[dict[str, Any]] = []
    previous_cycle: int | None = None

    for record in commits:
        insn = int(record["insn"]) & MASK32
        opcode = insn & 0x7F
        funct3 = (insn >> 12) & 0x7
        funct7 = (insn >> 25) & 0x7F
        rd = (insn >> 7) & 0x1F
        rs1 = (insn >> 15) & 0x1F
        rs2 = (insn >> 20) & 0x1F
        cycle = int(record["cycle"])

        if opcode == 0x33 and funct7 == 0x01:
            lhs = gpr[rs1]
            rhs = gpr[rs2]
            expected = _result(funct3, lhs, rhs)
            execution_cycles = _execution_cycles(funct3, rhs, profile)
            if previous_cycle is None:
                raise VerificationError("an RV32M instruction cannot be the first checked retirement")
            # The deterministic responder adds one IF transfer cycle between
            # consecutive retirements; the remaining cycles are ID/EX latency.
            expected_gap = execution_cycles + 1
            actual_gap = cycle - previous_cycle
            if actual_gap != expected_gap:
                raise VerificationError(
                    f"pc=0x{int(record['pc']):08x} {OP_NAMES[funct3]}: "
                    f"retire gap {actual_gap}, expected {expected_gap} "
                    f"({execution_cycles} execution cycles)"
                )
            expected_wb_valid = rd != 0
            if bool(record.get("wb_valid")) != expected_wb_valid:
                raise VerificationError(
                    f"pc=0x{int(record['pc']):08x} {OP_NAMES[funct3]}: bad wb_valid"
                )
            if expected_wb_valid:
                actual_rd = int(record.get("wb_rd", -1))
                actual = int(record.get("wb_data", -1)) & MASK32
                if actual_rd != rd or actual != expected:
                    raise VerificationError(
                        f"pc=0x{int(record['pc']):08x} {OP_NAMES[funct3]}: "
                        f"writeback x{actual_rd}=0x{actual:08x}, expected x{rd}=0x{expected:08x}"
                    )
            if int(record.get("len", 0)) != 4 or bool(record.get("mem_valid")) or bool(record.get("trap_valid")):
                raise VerificationError(
                    f"pc=0x{int(record['pc']):08x} {OP_NAMES[funct3]}: invalid retirement side effect"
                )
            seen_ops.add(funct3)
            if funct3 >= 4 and rhs == 0:
                zero_div_ops.add(funct3)
            if funct3 in (4, 6) and lhs == 0x80000000 and rhs == MASK32:
                overflow_ops.add(funct3)
            checked.append(
                {
                    "pc": int(record["pc"]),
                    "op": OP_NAMES[funct3],
                    "cycle": cycle,
                    "execution_cycles": execution_cycles,
                    "result": expected,
                }
            )

        if bool(record.get("wb_valid")):
            write_rd = int(record["wb_rd"])
            if write_rd:
                gpr[write_rd] = int(record["wb_data"]) & MASK32
        gpr[0] = 0
        previous_cycle = cycle

    if not checked:
        raise VerificationError(f"{path}: no RV32M retirements")
    if require_complete:
        missing_ops = sorted(set(range(8)) - seen_ops)
        missing_zero = sorted(set(range(4, 8)) - zero_div_ops)
        missing_overflow = sorted({4, 6} - overflow_ops)
        problems = []
        if missing_ops:
            problems.append("ops=" + ",".join(OP_NAMES[index] for index in missing_ops))
        if missing_zero:
            problems.append("zero-div=" + ",".join(OP_NAMES[index] for index in missing_zero))
        if missing_overflow:
            problems.append("overflow=" + ",".join(OP_NAMES[index] for index in missing_overflow))
        if problems:
            raise VerificationError("incomplete RV32M coverage: " + "; ".join(problems))

    return {
        "status": "pass",
        "profile": profile,
        "trace": str(path),
        "checked_instructions": len(checked),
        "operations": [OP_NAMES[index] for index in sorted(seen_ops)],
        "zero_division_operations": [OP_NAMES[index] for index in sorted(zero_div_ops)],
        "signed_overflow_operations": [OP_NAMES[index] for index in sorted(overflow_ops)],
        "records": checked,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument(
        "--profile", choices=("small", "maxperf", "cv32e40p"), default="small"
    )
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(
            args.trace, profile=args.profile, require_complete=args.require_complete
        )
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        "RV32M VERIFY PASS "
        f"trace={args.trace} profile={summary['profile']} "
        f"checked={summary['checked_instructions']} "
        f"ops={','.join(summary['operations'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

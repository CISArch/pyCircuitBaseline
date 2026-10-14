#!/usr/bin/env python3
"""Independently verify Zicsr semantics for an Ibex pipeline profile."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


MASK32 = (1 << 32) - 1
WRITABLE = {0x300, 0x305, 0x340, 0x341, 0x342}
COUNTERS = {0xC00, 0xC01, 0xC02, 0xC80, 0xC81, 0xC82}
SUPPORTED = WRITABLE | COUNTERS
COMMAND_NAMES = {1: "csrrw", 2: "csrrs", 3: "csrrc", 5: "csrrwi", 6: "csrrsi", 7: "csrrci"}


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
            if "cycle" not in record or "insn" not in record or "order" not in record:
                raise VerificationError(f"{path}:{line_number}: malformed commit record")
            commits.append(record)
    if not commits:
        raise VerificationError(f"{path}: no commit records")
    return commits


def _counter_value(address: int, record: dict[str, Any], profile: str) -> int:
    observation_lead = {"small": 1, "maxperf": 2, "cv32e40p": 3}[profile]
    cycle_before_retire = (int(record["cycle"]) - observation_lead) & ((1 << 64) - 1)
    instret_before_retire = int(record["order"]) & ((1 << 64) - 1)
    if address in (0xC00, 0xC01):
        return cycle_before_retire & MASK32
    if address == 0xC02:
        return instret_before_retire & MASK32
    if address in (0xC80, 0xC81):
        return (cycle_before_retire >> 32) & MASK32
    return (instret_before_retire >> 32) & MASK32


def verify(
    path: Path,
    *,
    profile: str = "small",
    require_complete: bool = False,
    require_illegal_write: bool = False,
) -> dict[str, Any]:
    if profile not in ("small", "maxperf", "cv32e40p"):
        raise VerificationError(f"unsupported CPU CSR profile: {profile}")
    commits = _load_commits(path)
    gpr = [0] * 32
    csr = {address: 0 for address in WRITABLE}
    seen_commands: set[int] = set()
    seen_addresses: set[int] = set()
    illegal_writes = 0
    checked = 0

    for record in commits:
        insn = int(record["insn"]) & MASK32
        opcode = insn & 0x7F
        funct3 = (insn >> 12) & 0x7
        rd = (insn >> 7) & 0x1F
        rs1 = (insn >> 15) & 0x1F
        address = (insn >> 20) & 0xFFF

        if opcode == 0x73 and funct3 in COMMAND_NAMES:
            immediate = funct3 >= 5
            source = rs1 if immediate else gpr[rs1]
            write_command = funct3 in (1, 5)
            set_clear_command = funct3 in (2, 3, 6, 7)
            write_intent = write_command or (set_clear_command and rs1 != 0)
            legal = address in SUPPORTED and not (address in COUNTERS and write_intent)
            checked += 1

            if not legal:
                if not bool(record.get("trap_valid")) or int(record.get("trap_cause", -1)) != 2:
                    raise VerificationError(
                        f"pc=0x{int(record['pc']):08x} {COMMAND_NAMES[funct3]} "
                        f"csr=0x{address:03x}: illegal access did not trap with cause 2"
                    )
                if bool(record.get("wb_valid")) or bool(record.get("mem_valid")):
                    raise VerificationError(
                        f"pc=0x{int(record['pc']):08x}: illegal CSR access has side effects"
                    )
                if address in COUNTERS and write_intent:
                    illegal_writes += 1
            else:
                old_value = (
                    csr[address]
                    if address in WRITABLE
                    else _counter_value(address, record, profile)
                )
                if bool(record.get("trap_valid")) or bool(record.get("mem_valid")) or int(record.get("len", 0)) != 4:
                    raise VerificationError(
                        f"pc=0x{int(record['pc']):08x} {COMMAND_NAMES[funct3]}: invalid retirement side effect"
                    )
                expected_wb_valid = rd != 0
                if bool(record.get("wb_valid")) != expected_wb_valid:
                    raise VerificationError(
                        f"pc=0x{int(record['pc']):08x} {COMMAND_NAMES[funct3]}: bad wb_valid"
                    )
                if expected_wb_valid:
                    actual_rd = int(record.get("wb_rd", -1))
                    actual_value = int(record.get("wb_data", -1)) & MASK32
                    if actual_rd != rd or actual_value != old_value:
                        raise VerificationError(
                            f"pc=0x{int(record['pc']):08x} {COMMAND_NAMES[funct3]}: "
                            f"writeback x{actual_rd}=0x{actual_value:08x}, "
                            f"expected x{rd}=0x{old_value:08x}"
                        )
                if write_intent:
                    if funct3 in (1, 5):
                        new_value = source
                    elif funct3 in (2, 6):
                        new_value = old_value | source
                    else:
                        new_value = old_value & (~source)
                    csr[address] = new_value & MASK32
                seen_commands.add(funct3)
                seen_addresses.add(address)

        if bool(record.get("wb_valid")):
            write_rd = int(record["wb_rd"])
            if write_rd:
                gpr[write_rd] = int(record["wb_data"]) & MASK32
        gpr[0] = 0

    if not checked:
        raise VerificationError(f"{path}: no Zicsr retirements")
    if require_complete:
        missing_commands = sorted(set(COMMAND_NAMES) - seen_commands)
        missing_addresses = sorted(SUPPORTED - seen_addresses)
        problems = []
        if missing_commands:
            problems.append("commands=" + ",".join(COMMAND_NAMES[index] for index in missing_commands))
        if missing_addresses:
            problems.append("csrs=" + ",".join(f"0x{address:03x}" for address in missing_addresses))
        if problems:
            raise VerificationError("incomplete Zicsr coverage: " + "; ".join(problems))
    if require_illegal_write and illegal_writes == 0:
        raise VerificationError("missing illegal read-only CSR write coverage")

    return {
        "status": "pass",
        "profile": profile,
        "trace": str(path),
        "checked_instructions": checked,
        "commands": [COMMAND_NAMES[index] for index in sorted(seen_commands)],
        "csr_addresses": [f"0x{address:03x}" for address in sorted(seen_addresses)],
        "illegal_read_only_writes": illegal_writes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument(
        "--profile", choices=("small", "maxperf", "cv32e40p"), default="small"
    )
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--require-illegal-write", action="store_true")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(
            args.trace,
            profile=args.profile,
            require_complete=args.require_complete,
            require_illegal_write=args.require_illegal_write,
        )
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        "ZICSR VERIFY PASS "
        f"trace={args.trace} profile={summary['profile']} "
        f"checked={summary['checked_instructions']} "
        f"illegal_writes={summary['illegal_read_only_writes']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

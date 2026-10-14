#!/usr/bin/env python3
"""Verify Ibex-small Zca encodings, instruction lengths, and cross-word timing."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


ZCA_FORMS = {
    "c.addi4spn",
    "c.lw",
    "c.sw",
    "c.addi",
    "c.jal",
    "c.j",
    "c.li",
    "c.lui",
    "c.addi16sp",
    "c.srli",
    "c.srai",
    "c.andi",
    "c.sub",
    "c.xor",
    "c.or",
    "c.and",
    "c.beqz",
    "c.bnez",
    "c.slli",
    "c.lwsp",
    "c.mv",
    "c.jr",
    "c.add",
    "c.ebreak",
    "c.jalr",
    "c.swsp",
}
COMPRESSED_CONTROL = {"c.jal", "c.j", "c.beqz", "c.bnez", "c.jr", "c.jalr", "c.ebreak"}


class VerificationError(RuntimeError):
    pass


def classify_zca(instruction: int) -> str | None:
    c = instruction & 0xFFFF
    quadrant = c & 0x3
    funct3 = (c >> 13) & 0x7
    rd = (c >> 7) & 0x1F
    rs2 = (c >> 2) & 0x1F
    bit12 = (c >> 12) & 1

    if quadrant == 0:
        if funct3 == 0:
            return "c.addi4spn" if ((c >> 5) & 0xFF) != 0 else None
        if funct3 == 2:
            return "c.lw"
        if funct3 == 6:
            return "c.sw"
        return None
    if quadrant == 1:
        if funct3 == 0:
            return "c.addi"
        if funct3 == 1:
            return "c.jal"
        if funct3 == 2:
            return "c.li"
        if funct3 == 3:
            if ((bit12 << 5) | ((c >> 2) & 0x1F)) == 0:
                return None
            return "c.addi16sp" if rd == 2 else "c.lui"
        if funct3 == 4:
            subop = (c >> 10) & 0x3
            if subop == 0:
                return "c.srli" if bit12 == 0 else None
            if subop == 1:
                return "c.srai" if bit12 == 0 else None
            if subop == 2:
                return "c.andi"
            selector = (bit12 << 2) | ((c >> 5) & 0x3)
            return ("c.sub", "c.xor", "c.or", "c.and")[selector] if selector < 4 else None
        if funct3 == 5:
            return "c.j"
        if funct3 == 6:
            return "c.beqz"
        if funct3 == 7:
            return "c.bnez"
        return None
    if quadrant == 2:
        if funct3 == 0:
            return "c.slli" if bit12 == 0 else None
        if funct3 == 2:
            return "c.lwsp" if rd != 0 else None
        if funct3 == 4:
            if bit12 == 0:
                if rs2 != 0:
                    return "c.mv"
                return "c.jr" if rd != 0 else None
            if rs2 != 0:
                return "c.add"
            return "c.ebreak" if rd == 0 else "c.jalr"
        if funct3 == 6:
            return "c.swsp"
    return None


def _load_commits(path: Path) -> list[dict[str, Any]]:
    commits: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("type") == "start":
                continue
            required = {"cycle", "order", "pc", "insn", "len", "next_pc"}
            if not required.issubset(record):
                raise VerificationError(f"{path}:{line_number}: malformed commit record")
            commits.append(record)
    if not commits:
        raise VerificationError(f"{path}: no commit records")
    return commits


def verify(
    path: Path,
    *,
    require_complete: bool = False,
    require_illegal: bool = False,
) -> dict[str, Any]:
    commits = _load_commits(path)
    forms: set[str] = set()
    compressed = 0
    uncompressed = 0
    illegal = 0
    crossed = 0
    high_half = 0
    previous: dict[str, Any] | None = None

    for record in commits:
        pc = int(record["pc"])
        insn = int(record["insn"])
        length = int(record["len"])
        cycle = int(record["cycle"])
        if pc & 1:
            raise VerificationError(f"pc=0x{pc:08x}: instruction is not half-word aligned")
        if previous is not None and not bool(previous.get("trap_valid")):
            expected_pc = int(previous["next_pc"])
            if pc != expected_pc:
                raise VerificationError(
                    f"order={record['order']}: pc=0x{pc:08x}, previous next_pc=0x{expected_pc:08x}"
                )

        if (insn & 0x3) != 0x3:
            compressed += 1
            if length != 2 or insn >> 16:
                raise VerificationError(
                    f"pc=0x{pc:08x}: compressed encoding must be zero-extended with len=2"
                )
            form = classify_zca(insn)
            if form is None:
                illegal += 1
                if not bool(record.get("trap_valid")) or int(record.get("trap_cause", -1)) != 2:
                    raise VerificationError(
                        f"pc=0x{pc:08x}: reserved compressed encoding did not trap with cause 2"
                    )
            else:
                forms.add(form)
                if form not in COMPRESSED_CONTROL and not bool(record.get("trap_valid")):
                    expected_next = (pc + 2) & 0xFFFFFFFF
                    if int(record["next_pc"]) != expected_next:
                        raise VerificationError(
                            f"pc=0x{pc:08x} {form}: next_pc=0x{int(record['next_pc']):08x}, "
                            f"expected 0x{expected_next:08x}"
                        )
            if (pc & 2) and form not in {"c.lw", "c.sw", "c.lwsp", "c.swsp"}:
                if previous is not None and cycle - int(previous["cycle"]) == 2:
                    high_half += 1
        else:
            uncompressed += 1
            if length != 4:
                raise VerificationError(f"pc=0x{pc:08x}: 32-bit encoding has len={length}, expected 4")
            opcode = insn & 0x7F
            if opcode not in {0x63, 0x67, 0x6F, 0x73} and not bool(record.get("trap_valid")):
                expected_next = (pc + 4) & 0xFFFFFFFF
                if int(record["next_pc"]) != expected_next:
                    raise VerificationError(
                        f"pc=0x{pc:08x}: next_pc=0x{int(record['next_pc']):08x}, "
                        f"expected 0x{expected_next:08x}"
                    )
            funct7 = (insn >> 25) & 0x7F
            is_m = opcode == 0x33 and funct7 == 1
            is_memory = opcode in {0x03, 0x23}
            if (pc & 2) and not is_m and not is_memory and previous is not None:
                gap = cycle - int(previous["cycle"])
                if gap != 4:
                    raise VerificationError(
                        f"pc=0x{pc:08x}: cross-word retire gap {gap}, expected 4"
                    )
                crossed += 1
        previous = record

    if require_complete:
        missing = sorted(ZCA_FORMS - forms)
        if missing:
            raise VerificationError("incomplete Zca coverage: " + ",".join(missing))
        if crossed == 0:
            raise VerificationError("missing cross-word 32-bit instruction coverage")
        if high_half == 0:
            raise VerificationError("missing high-half compressed instruction coverage")
    if require_illegal and illegal == 0:
        raise VerificationError("missing reserved compressed-instruction trap coverage")

    return {
        "status": "pass",
        "trace": str(path),
        "compressed_instructions": compressed,
        "uncompressed_instructions": uncompressed,
        "forms": sorted(forms),
        "illegal_encodings": illegal,
        "cross_word_32bit": crossed,
        "high_half_compressed": high_half,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--require-illegal", action="store_true")
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = verify(
            args.trace,
            require_complete=args.require_complete,
            require_illegal=args.require_illegal,
        )
    except (OSError, ValueError, json.JSONDecodeError, VerificationError) as exc:
        parser.error(str(exc))
    if args.summary:
        args.summary.parent.mkdir(parents=True, exist_ok=True)
        args.summary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(
        "ZCA VERIFY PASS "
        f"trace={args.trace} compressed={summary['compressed_instructions']} "
        f"forms={len(summary['forms'])} crossed={summary['cross_word_32bit']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

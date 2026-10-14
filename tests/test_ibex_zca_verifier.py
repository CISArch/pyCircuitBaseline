from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


HEADER = {"type": "start", "commit_schema_id": "LC-COMMIT-BUNDLE-V2"}


def _row(
    cycle: int,
    order: int,
    pc: int,
    insn: int,
    length: int,
    *,
    trap: bool = False,
) -> dict[str, int]:
    return {
        "cycle": cycle,
        "order": order,
        "pc": pc,
        "insn": insn,
        "len": length,
        "next_pc": pc if trap else pc + length,
        "wb_valid": 0,
        "mem_valid": 0,
        "trap_valid": int(trap),
        "trap_cause": 2 if trap else 0,
    }


def _write(path: Path, rows: list[dict[str, int]]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(HEADER) + "\n")
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_ibex_zca.py"


def _run(trace: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_tool()), str(trace), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_zca_verifier_accepts_cross_word_and_high_half_sequence(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, 0, 0x0001, 2),  # c.nop
            _row(7, 1, 2, 0x00900293, 4),  # cross-word addi
            _row(9, 2, 6, 0x0285, 2),  # high-half c.addi
        ],
    )
    result = _run(trace)
    assert result.returncode == 0, result.stdout
    assert "crossed=1" in result.stdout


def test_zca_verifier_requires_reserved_encoding_trap(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(3, 0, 0, 0x0000, 2, trap=True)])
    result = _run(trace, "--require-illegal")
    assert result.returncode == 0, result.stdout


def test_zca_verifier_rejects_wrong_compressed_length(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(3, 0, 0, 0x0001, 4)])
    result = _run(trace)
    assert result.returncode != 0
    assert "len=2" in result.stdout

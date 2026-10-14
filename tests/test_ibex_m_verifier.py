from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


HEADER = {"type": "start", "commit_schema_id": "LC-COMMIT-BUNDLE-V2"}


def _row(cycle: int, pc: int, insn: int, *, rd: int = 0, data: int = 0) -> dict[str, int]:
    return {
        "cycle": cycle,
        "order": pc // 4,
        "pc": pc,
        "insn": insn,
        "len": 4,
        "next_pc": pc + 4,
        "wb_valid": int(rd != 0),
        "wb_rd": rd,
        "wb_data": data & 0xFFFFFFFF,
        "mem_valid": 0,
        "trap_valid": 0,
    }


def _addi(rd: int, rs1: int, immediate: int) -> int:
    return ((immediate & 0xFFF) << 20) | (rs1 << 15) | (rd << 7) | 0x13


def _m(funct3: int, rd: int, rs1: int, rs2: int) -> int:
    return (1 << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | 0x33


def _write(path: Path, rows: list[dict[str, int]]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(HEADER) + "\n")
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_ibex_m.py"


def test_rv32m_verifier_accepts_signed_division_result_and_latency(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, _addi(1, 0, -20), rd=1, data=-20),
            _row(5, 4, _addi(2, 0, 3), rd=2, data=3),
            _row(43, 8, _m(4, 3, 1, 2), rd=3, data=-6),
        ],
    )
    result = subprocess.run(
        [sys.executable, str(_tool()), str(trace)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert result.returncode == 0, result.stdout
    assert "checked=1" in result.stdout


def test_rv32m_verifier_checks_fast_divide_by_zero_path(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, _addi(1, 0, -20), rd=1, data=-20),
            _row(6, 4, _m(4, 3, 1, 0), rd=3, data=-1),
        ],
    )
    result = subprocess.run(
        [sys.executable, str(_tool()), str(trace)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert result.returncode == 0, result.stdout


def test_rv32m_verifier_rejects_shared_backend_timing_bug(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, _addi(1, 0, 2), rd=1, data=2),
            _row(6, 4, _m(0, 3, 1, 1), rd=3, data=4),
        ],
    )
    result = subprocess.run(
        [sys.executable, str(_tool()), str(trace)],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert result.returncode != 0
    assert "retire gap 3, expected 4" in result.stdout


def test_rv32m_verifier_accepts_maxperf_single_cycle_mul(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, _addi(1, 0, 2), rd=1, data=2),
            _row(5, 4, _m(0, 3, 1, 1), rd=3, data=4),
        ],
    )
    result = subprocess.run(
        [sys.executable, str(_tool()), str(trace), "--profile", "maxperf"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert result.returncode == 0, result.stdout
    assert "profile=maxperf" in result.stdout


def test_rv32m_verifier_accepts_cv32e40p_single_cycle_mul(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(4, 0, _addi(1, 0, 2), rd=1, data=2),
            _row(6, 4, _m(0, 3, 1, 1), rd=3, data=4),
        ],
    )
    result = subprocess.run(
        [sys.executable, str(_tool()), str(trace), "--profile", "cv32e40p"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    assert result.returncode == 0, result.stdout
    assert "profile=cv32e40p" in result.stdout

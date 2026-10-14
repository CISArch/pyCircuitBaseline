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
    *,
    rd: int = 0,
    data: int = 0,
    trap: bool = False,
) -> dict[str, int]:
    return {
        "cycle": cycle,
        "order": order,
        "pc": pc,
        "insn": insn,
        "len": 4,
        "next_pc": pc if trap else pc + 4,
        "wb_valid": int(rd != 0 and not trap),
        "wb_rd": rd,
        "wb_data": data & 0xFFFFFFFF,
        "mem_valid": 0,
        "trap_valid": int(trap),
        "trap_cause": 2 if trap else 0,
    }


def _addi(rd: int, immediate: int) -> int:
    return ((immediate & 0xFFF) << 20) | (rd << 7) | 0x13


def _csr(address: int, funct3: int, rd: int, rs1_or_zimm: int) -> int:
    return (address << 20) | (rs1_or_zimm << 15) | (funct3 << 12) | (rd << 7) | 0x73


def _write(path: Path, rows: list[dict[str, int]]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(HEADER) + "\n")
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_ibex_csr.py"


def _run(trace: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(_tool()), str(trace), *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_zicsr_verifier_tracks_old_value_and_register_source(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(
        trace,
        [
            _row(3, 0, 0, _addi(1, 5), rd=1, data=5),
            _row(5, 1, 4, _csr(0x340, 1, 2, 1), rd=2, data=0),
            _row(7, 2, 8, _csr(0x340, 2, 3, 0), rd=3, data=5),
        ],
    )
    result = _run(trace)
    assert result.returncode == 0, result.stdout
    assert "checked=2" in result.stdout


def test_zicsr_verifier_checks_counter_observation_cycle(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(5, 0, 0, _csr(0xC00, 2, 1, 0), rd=1, data=4)])
    assert _run(trace).returncode == 0
    bad = tmp_path / "bad.jsonl"
    _write(bad, [_row(5, 0, 0, _csr(0xC00, 2, 1, 0), rd=1, data=5)])
    result = _run(bad)
    assert result.returncode != 0
    assert "expected x1=0x00000004" in result.stdout


def test_zicsr_verifier_requires_read_only_write_trap(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(3, 0, 0, _csr(0xC00, 1, 0, 0), trap=True)])
    result = _run(trace, "--require-illegal-write")
    assert result.returncode == 0, result.stdout
    assert "illegal_writes=1" in result.stdout


def test_zicsr_verifier_accounts_for_maxperf_writeback_stage(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(5, 0, 0, _csr(0xC00, 2, 1, 0), rd=1, data=3)])
    result = _run(trace, "--profile", "maxperf")
    assert result.returncode == 0, result.stdout
    assert "profile=maxperf" in result.stdout


def test_zicsr_verifier_accounts_for_cv32e40p_retirement_stage(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write(trace, [_row(5, 0, 0, _csr(0xC00, 2, 1, 0), rd=1, data=2)])
    result = _run(trace, "--profile", "cv32e40p")
    assert result.returncode == 0, result.stdout
    assert "profile=cv32e40p" in result.stdout

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write_pair(
    root: Path,
    *,
    profile: str = "small",
    pyc_cycle: int = 59,
    official_cycle: int = 33,
    drift_index: int | None = None,
) -> tuple[Path, Path]:
    pyc_path = root / "pyc.jsonl"
    official_path = root / "official.jsonl"
    pyc_header = {"type": "start", "commit_schema_id": "LC-COMMIT-BUNDLE-V2"}
    official_header = {
        "type": "start",
        "commit_schema_id": "RISCV-FORMAL-RVFI-IBEX-V1",
        "upstream_commit": "7b5df75a041affe56e8c235260f98a09b3319008",
        "config": profile,
        "iterations": 1,
    }
    with pyc_path.open("w", encoding="utf-8") as pyc_stream, official_path.open(
        "w", encoding="utf-8"
    ) as official_stream:
        pyc_stream.write(json.dumps(pyc_header) + "\n")
        official_stream.write(json.dumps(official_header) + "\n")
        for order in range(21):
            is_m = order == 5
            is_mem = order < 4
            is_store = order in (2, 3)
            is_trap = order == 20
            instruction = 0x02000033 if is_m else (0x00100073 if is_trap else 0x13)
            pyc = {
                "cycle": pyc_cycle if is_trap else order + 1,
                "order": order,
                "pc": 4 * order,
                "insn": instruction,
                "len": 4,
                "next_pc": 4 * order + 4,
                "wb_valid": int(not is_mem and not is_trap),
                "wb_rd": 1,
                "wb_data": order,
                "mem_valid": int(is_mem),
                "mem_is_store": int(is_store),
                "mem_addr": 0x400 + 4 * order,
                "mem_rmask": 0 if is_store else 15,
                "mem_wmask": 15 if is_store else 0,
                "mem_rdata": order,
                "mem_wdata": order,
                "trap_valid": int(is_trap),
                "trap_cause": 3 if is_trap else 0,
            }
            official = dict(pyc)
            official["cycle"] = official_cycle if is_trap else order + 1
            official["pc"] += 0x80
            official["next_pc"] += 0x80
            official["rvfi_order_raw"] = order + 1
            if drift_index == order:
                official["wb_data"] += 1
            pyc_stream.write(json.dumps(pyc) + "\n")
            official_stream.write(json.dumps(official) + "\n")
    return pyc_path, official_path


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_ibex_official_equivalence.py"


def _run(
    pyc: Path, official: Path, *, profile: str = "small"
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            str(pyc),
            str(official),
            "--iterations",
            "1",
            "--profile",
            profile,
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_accepts_normalized_official_trace(tmp_path: Path) -> None:
    pyc, official = _write_pair(tmp_path)
    result = _run(pyc, official)
    assert result.returncode == 0, result.stdout
    assert "pyc_cycles=59 official_cycles=33" in result.stdout


def test_rejects_architectural_drift(tmp_path: Path) -> None:
    pyc, official = _write_pair(tmp_path, drift_index=5)
    result = _run(pyc, official)
    assert result.returncode != 0
    assert "record 5 field wb_data" in result.stdout


def test_rejects_official_cycle_drift(tmp_path: Path) -> None:
    pyc, official = _write_pair(tmp_path, official_cycle=34)
    result = _run(pyc, official)
    assert result.returncode != 0
    assert "official final cycle=34 expected=33" in result.stdout


def test_accepts_maxperf_profile(tmp_path: Path) -> None:
    pyc, official = _write_pair(
        tmp_path,
        profile="maxperf",
        pyc_cycle=58,
        official_cycle=29,
    )
    result = _run(pyc, official, profile="maxperf")
    assert result.returncode == 0, result.stdout
    assert "pyc_cycles=58 official_cycles=29" in result.stdout

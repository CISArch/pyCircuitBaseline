from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


HEADER = {"type": "start", "commit_schema_id": "LC-COMMIT-BUNDLE-V2"}


def _write_one_iteration(path: Path, *, final_cycle: int = 59) -> None:
    with path.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(HEADER) + "\n")
        for order in range(21):
            record = {
                "cycle": final_cycle if order == 20 else order + 1,
                "order": order,
                "pc": order * 4,
                "insn": 0x02000033 if order == 4 else 0x00000013,
                "len": 4,
                "next_pc": order * 4 + 4,
                "wb_valid": 0,
                "mem_valid": int(order < 4),
                "trap_valid": int(order == 20),
                "trap_cause": 3 if order == 20 else 0,
            }
            stream.write(json.dumps(record) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_ibex_perf.py"


def _run(trace: Path, *, profile: str = "small") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            str(trace),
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


def test_perf_mix_verifier_accepts_frozen_counts(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write_one_iteration(trace)
    result = _run(trace)
    assert result.returncode == 0, result.stdout
    assert "commits=21 final_cycle=59" in result.stdout


def test_perf_mix_verifier_rejects_cycle_drift(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write_one_iteration(trace, final_cycle=60)
    result = _run(trace)
    assert result.returncode != 0
    assert "final_cycle=60 expected=59" in result.stdout


def test_perf_mix_verifier_accepts_maxperf_counts(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write_one_iteration(trace, final_cycle=58)
    result = _run(trace, profile="maxperf")
    assert result.returncode == 0, result.stdout
    assert "profile=maxperf" in result.stdout


def test_perf_mix_verifier_accepts_cv32e40p_counts(tmp_path: Path) -> None:
    trace = tmp_path / "trace.jsonl"
    _write_one_iteration(trace, final_cycle=59)
    result = _run(trace, profile="cv32e40p")
    assert result.returncode == 0, result.stdout
    assert "profile=cv32e40p" in result.stdout

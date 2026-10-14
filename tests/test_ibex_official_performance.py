from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _write_logs(root: Path, *, profile: str = "small", drift: bool = False) -> None:
    pyc_cycles = 59 if profile == "small" else 58
    official_cycles = 33 if profile == "small" else 29
    official_backend = (
        "official-ibex-verilator"
        if profile == "small"
        else "official-ibex-maxperf-verilator"
    )
    rows = {
        "pyc_cpp": ("cpp", pyc_cycles, 100.0, 60.0),
        "pyc_verilator": ("verilog", pyc_cycles, 200.0, 120.0),
        "official_verilator": (official_backend, official_cycles, 300.0, 180.0),
    }
    for prefix, (backend, cycles, cps, ips) in rows.items():
        for trial in range(1, 4):
            actual_cycles = cycles + int(drift and prefix == "official_verilator" and trial == 2)
            suffix = " signature=42 mcycle=31" if prefix == "official_verilator" else ""
            (root / f"{prefix}_{trial}.log").write_text(
                f"RESULT backend={backend} cycles={actual_cycles} commits=21 "
                f"seconds=0.100 cycles_per_second={cps + trial} "
                f"instructions_per_second={ips + trial}{suffix}\n",
                encoding="utf-8",
            )


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "summarize_ibex_official_performance.py"


def _run(root: Path, *, profile: str = "small") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            "--log-dir",
            str(root),
            "--iterations",
            "1",
            "--repeats",
            "3",
            "--profile",
            profile,
            "--summary",
            str(root / "summary.json"),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_summarizes_valid_trials(tmp_path: Path) -> None:
    _write_logs(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "official_vs_pyc_cpp=" in result.stdout
    assert (tmp_path / "summary.json").is_file()


def test_rejects_cycle_drift(tmp_path: Path) -> None:
    _write_logs(tmp_path, drift=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "official_verilator trial 2: cycles=34 expected=33" in result.stdout


def test_summarizes_maxperf_trials(tmp_path: Path) -> None:
    _write_logs(tmp_path, profile="maxperf")
    result = _run(tmp_path, profile="maxperf")
    assert result.returncode == 0, result.stdout
    assert "official_vs_pyc_cpp=" in result.stdout

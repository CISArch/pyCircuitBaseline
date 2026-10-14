from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write_logs(root: Path, *, drift: bool = False, wrong_backend: bool = False) -> None:
    rows = {
        "generated_cpp": ("cpp", 100.0, 60.0),
        "generated_verilator": ("verilog", 200.0, 120.0),
        "handwritten_cpp": ("handwritten-cpp", 400.0, 240.0),
    }
    for prefix, (backend, cps, ips) in rows.items():
        for trial in range(1, 4):
            actual_cycles = 59 + int(drift and prefix == "handwritten_cpp" and trial == 2)
            actual_backend = "cpp" if wrong_backend and prefix == "handwritten_cpp" else backend
            (root / f"{prefix}_{trial}.log").write_text(
                f"RESULT backend={actual_backend} cycles={actual_cycles} commits=21 "
                f"seconds=0.100 cycles_per_second={cps + trial} "
                f"instructions_per_second={ips + trial}\n",
                encoding="utf-8",
            )


def _tool() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "flows"
        / "tools"
        / "summarize_ibex_handwritten_performance.py"
    )


def _run(root: Path) -> subprocess.CompletedProcess[str]:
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
            "--summary",
            str(root / "summary.json"),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_summarizes_valid_handwritten_trials(tmp_path: Path) -> None:
    _write_logs(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["ratios"]["handwritten_vs_generated_cpp"] > 3.0
    assert summary["ratios"]["handwritten_vs_generated_verilator"] > 1.0


def test_rejects_handwritten_cycle_drift(tmp_path: Path) -> None:
    _write_logs(tmp_path, drift=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "handwritten_cpp trial 2: cycles=60 expected=59" in result.stdout


def test_rejects_handwritten_backend_spoof(tmp_path: Path) -> None:
    _write_logs(tmp_path, wrong_backend=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "backend='cpp' expected='handwritten-cpp'" in result.stdout

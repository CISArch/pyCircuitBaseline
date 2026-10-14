from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write(root: Path, key: str, backend: str, cycles: int, commits: int) -> None:
    for trial in range(1, 4):
        (root / f"{key}_{trial}.log").write_text(
            f"RESULT backend={backend} cycles={cycles} commits={commits} "
            f"seconds=1.0 cycles_per_second={cycles + trial}.0 "
            f"instructions_per_second={commits + trial}.0\n",
            encoding="utf-8",
        )


def _run(root: Path, *models: str) -> subprocess.CompletedProcess[str]:
    tool = (
        Path(__file__).resolve().parents[1]
        / "flows"
        / "tools"
        / "summarize_cpu_performance_matrix.py"
    )
    command = [
        sys.executable,
        str(tool),
        "--log-dir",
        str(root),
        "--repeats",
        "3",
        "--expected-commits",
        "21",
        "--reference",
        "generated_cpp",
        "--summary",
        str(root / "summary.json"),
    ]
    for model in models:
        command.extend(("--model", model))
    return subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_accepts_explicit_four_model_matrix(tmp_path: Path) -> None:
    specs = (
        ("generated_cpp", "cpp", 58),
        ("generated_verilator", "verilog", 58),
        ("handwritten_cpp", "handwritten-cpp", 58),
        ("official_verilator", "official", 29),
    )
    for spec in specs:
        _write(tmp_path, *spec, commits=21)
    result = _run(tmp_path, *(f"{key}:{backend}:{cycles}" for key, backend, cycles in specs))
    assert result.returncode == 0, result.stdout
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["status"] == "pass"
    assert len(summary["models"]) == 4


def test_rejects_backend_identity_drift(tmp_path: Path) -> None:
    _write(tmp_path, "generated_cpp", "not-cpp", 58, 21)
    _write(tmp_path, "handwritten_cpp", "handwritten-cpp", 58, 21)
    result = _run(
        tmp_path,
        "generated_cpp:cpp:58",
        "handwritten_cpp:handwritten-cpp:58",
    )
    assert result.returncode != 0
    assert "backend='not-cpp' expected='cpp'" in result.stdout

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _tool() -> Path:
    return (
        Path(__file__).resolve().parents[1]
        / "flows"
        / "tools"
        / "summarize_native_regfile_performance.py"
    )


def _write_logs(
    root: Path,
    *,
    checksum_drift: bool = False,
    cycle_drift: bool = False,
    model_spoof: bool = False,
) -> None:
    rates = {"generated": 100.0, "handwritten": 25000.0}
    for model, rate in rates.items():
        for trial in range(1, 4):
            actual_model = (
                "generated"
                if model_spoof and model == "handwritten" and trial == 2
                else model
            )
            cycles = (
                1001 if cycle_drift and model == "handwritten" and trial == 2 else 1000
            )
            checksum = (
                0xBAD
                if checksum_drift and model == "handwritten" and trial == 2
                else 0x1234
            )
            (root / f"{model}_{trial}.log").write_text(
                f"RESULT model={actual_model} cycles={cycles} seconds=1.0 "
                f"cycles_per_second={rate + trial} checksum=0x{checksum:x}\n",
                encoding="utf-8",
            )


def _run(root: Path, *, minimum_ratio: str = "10") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            "--log-dir",
            str(root),
            "--cycles",
            "1000",
            "--repeats",
            "3",
            "--minimum-ratio",
            minimum_ratio,
            "--summary",
            str(root / "summary.json"),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_summarizes_equivalent_trials(tmp_path: Path) -> None:
    _write_logs(tmp_path)
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["checksum"] == "0x1234"
    assert summary["ratios"]["handwritten_vs_generated_median"] > 200
    assert summary["ratios"]["handwritten_min_vs_generated_max"] > 200


def test_rejects_checksum_drift(tmp_path: Path) -> None:
    _write_logs(tmp_path, checksum_drift=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "checksum drift" in result.stdout


def test_rejects_cycle_drift(tmp_path: Path) -> None:
    _write_logs(tmp_path, cycle_drift=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "handwritten trial 2: cycles=1001 expected=1000" in result.stdout


def test_rejects_model_spoof(tmp_path: Path) -> None:
    _write_logs(tmp_path, model_spoof=True)
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "model='generated' expected='handwritten'" in result.stdout


def test_rejects_ratio_below_guard(tmp_path: Path) -> None:
    _write_logs(tmp_path)
    result = _run(tmp_path, minimum_ratio="1000")
    assert result.returncode != 0
    assert "below minimum" in result.stdout

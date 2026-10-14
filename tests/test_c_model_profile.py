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
        / "summarize_c_model_profile.py"
    )


def _write_sample(
    root: Path,
    key: str,
    identity_field: str,
    identity_value: str,
    *,
    model_cycles: int,
    host_instructions: int,
    spoof: bool = False,
    omit_branches: bool = False,
) -> None:
    seconds = 0.001
    rate = model_cycles / seconds
    actual_identity = "spoofed" if spoof else identity_value
    (root / f"{key}.result.log").write_text(
        f"RESULT {identity_field}={actual_identity} cycles={model_cycles} "
        f"seconds={seconds} cycles_per_second={rate}\n",
        encoding="utf-8",
    )
    (root / f"{key}.exit_code").write_text("0\n", encoding="utf-8")
    rows = [
        "1;msec;task-clock:u;1;100.00;;CPUs utilized",
        f"{host_instructions};;cycles:u;1;100.00;;GHz",
        f"{host_instructions};;instructions:u;1;100.00;;insn per cycle",
    ]
    if not omit_branches:
        rows.extend(
            (
                "1000;;branches:u;1;100.00;;M/sec",
                "10;;branch-misses:u;1;100.00;;of all branches",
            )
        )
    (root / f"{key}.perf.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")


def _run(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            "--profile-dir",
            str(root),
            "--sample",
            "generated:model:generated",
            "--sample",
            "handwritten:model:handwritten",
            "--pair",
            "native_regfile:generated:handwritten",
            "--summary",
            str(root / "summary.json"),
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_decomposes_runtime_gap(tmp_path: Path) -> None:
    _write_sample(
        tmp_path,
        "generated",
        "model",
        "generated",
        model_cycles=100,
        host_instructions=10_000,
    )
    _write_sample(
        tmp_path,
        "handwritten",
        "model",
        "handwritten",
        model_cycles=1000,
        host_instructions=10_000,
    )
    (tmp_path / "generated.cache.perf.csv").write_text(
        "100;;L1-dcache-loads:u;1;100.00;;\n"
        "10;;L1-dcache-load-misses:u;1;100.00;;\n"
        "5;;L1-icache-load-misses:u;1;100.00;;\n"
        "1;;LLC-loads:u;1;100.00;;\n"
        "0;;LLC-load-misses:u;1;100.00;;\n"
        "0;;iTLB-load-misses:u;1;100.00;;\n",
        encoding="utf-8",
    )
    (tmp_path / "generated_hotspot.report.txt").write_text(
        " 60.00% command object [.] pyc::gen::model::eval\n"
        " 20.00% command object [.] pyc::gen::model::tick_compute\n"
        " 10.00% command object [.] pyc::gen::model::tick_commit\n"
        " 10.00% command object [.] main\n",
        encoding="utf-8",
    )
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    pair = summary["pairs"]["native_regfile"]
    assert pair["runtime_speedup"] == 10.0
    assert pair["host_instruction_work_ratio"] == 10.0
    assert pair["counter_predicted_speedup"] == 10.0
    generated = summary["samples"]["generated"]
    assert generated["normalized"]["L1-dcache-loads_per_model_cycle"] == 1.0
    assert generated["hotspots"]["combinational_percent"] == 60.0


def test_rejects_identity_spoof(tmp_path: Path) -> None:
    _write_sample(
        tmp_path,
        "generated",
        "model",
        "generated",
        model_cycles=100,
        host_instructions=10_000,
        spoof=True,
    )
    _write_sample(
        tmp_path,
        "handwritten",
        "model",
        "handwritten",
        model_cycles=1000,
        host_instructions=10_000,
    )
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "model='spoofed' expected='generated'" in result.stdout


def test_rejects_missing_hardware_counter(tmp_path: Path) -> None:
    _write_sample(
        tmp_path,
        "generated",
        "model",
        "generated",
        model_cycles=100,
        host_instructions=10_000,
        omit_branches=True,
    )
    _write_sample(
        tmp_path,
        "handwritten",
        "model",
        "handwritten",
        model_cycles=1000,
        host_instructions=10_000,
    )
    result = _run(tmp_path)
    assert result.returncode != 0
    assert "missing perf events" in result.stdout

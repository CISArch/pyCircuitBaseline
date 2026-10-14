from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


HEADER = {"type": "start", "commit_schema_id": "LC-COMMIT-BUNDLE-V2"}


def _row(cycle: int, order: int) -> dict[str, int]:
    return {
        "cycle": cycle,
        "order": order,
        "pc": order * 4,
        "insn": 0x13,
        "len": 4,
        "next_pc": order * 4 + 4,
        "wb_valid": 0,
        "mem_valid": 0,
        "trap_valid": 0,
    }


def _write(path: Path, rows: list[dict[str, int]], *, backend: str = "") -> None:
    with path.open("w", encoding="utf-8") as stream:
        header = dict(HEADER)
        if backend:
            header["backend"] = backend
        stream.write(json.dumps(header) + "\n")
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows" / "tools" / "verify_cpu_equivalence.py"


def test_exact_cpu_equivalence_accepts_identical_cycle_trace(tmp_path: Path) -> None:
    reference = tmp_path / "reference.jsonl"
    candidate = tmp_path / "candidate.jsonl"
    rows = [_row(3, 0), _row(5, 1)]
    _write(reference, rows)
    _write(candidate, rows)
    result = subprocess.run(
        [sys.executable, str(_tool()), str(reference), str(candidate)],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 0, result.stdout
    assert "exact cycle/retirement equality" in result.stdout


def test_exact_cpu_equivalence_rejects_cycle_drift_and_writes_dfx(tmp_path: Path) -> None:
    reference = tmp_path / "reference.jsonl"
    candidate = tmp_path / "candidate.jsonl"
    dump = tmp_path / "dfx"
    _write(reference, [_row(3, 0), _row(5, 1)])
    _write(candidate, [_row(3, 0), _row(6, 1)])
    result = subprocess.run(
        [sys.executable, str(_tool()), str(reference), str(candidate), "--dump-dir", str(dump)],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 1, result.stdout
    assert "field=cycle" in result.stdout
    mismatch = json.loads((dump / "mismatch.json").read_text(encoding="utf-8"))
    assert mismatch["mismatch"]["index"] == 1
    assert mismatch["mismatch"]["field"] == "cycle"
    assert (dump / "trace_config.json").is_file()


def test_exact_cpu_equivalence_rejects_noncontiguous_order(tmp_path: Path) -> None:
    reference = tmp_path / "reference.jsonl"
    candidate = tmp_path / "candidate.jsonl"
    _write(reference, [_row(3, 0), _row(5, 2)])
    _write(candidate, [_row(3, 0), _row(5, 1)])
    result = subprocess.run(
        [sys.executable, str(_tool()), str(reference), str(candidate)],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 2, result.stdout
    assert "expected 1" in result.stdout


def test_exact_cpu_equivalence_checks_requested_backend_identity(tmp_path: Path) -> None:
    reference = tmp_path / "reference.jsonl"
    candidate = tmp_path / "candidate.jsonl"
    rows = [_row(3, 0), _row(5, 1)]
    _write(reference, rows, backend="cpp")
    _write(candidate, rows, backend="verilog")
    result = subprocess.run(
        [
            sys.executable,
            str(_tool()),
            str(reference),
            str(candidate),
            "--reference-backend",
            "cpp",
            "--candidate-backend",
            "handwritten-cpp",
        ],
        text=True,
        stdout=subprocess.PIPE,
        check=False,
    )
    assert result.returncode == 2, result.stdout
    assert "candidate backend='verilog', expected 'handwritten-cpp'" in result.stdout

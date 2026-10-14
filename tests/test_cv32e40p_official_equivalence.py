from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write(
    path: Path, backend: str, *, bad_pc: bool = False, bad_cycle: bool = False
) -> None:
    rows = []
    final_cycle = 29 if backend.startswith("official") else 59
    for order in range(21):
        compressed = order == 1
        pc = order * 4 - (2 if order > 1 else 0)
        if bad_pc and order == 7:
            pc += 4
        rows.append(
            {
                "cycle": final_cycle - 20 + order + int(bad_cycle and order == 20),
                "order": order,
                "pc": pc,
                "insn": (0x00000013 if backend.startswith("official") else 0x0001)
                if compressed
                else 0x00000013,
                "len": 2 if compressed else 4,
                "trap_valid": int(order == 20),
                "trap_cause": 3 if order == 20 else 0,
            }
        )
    with path.open("w", encoding="utf-8") as stream:
        stream.write(
            json.dumps(
                {
                    "type": "start",
                    "commit_schema_id": "LC-COMMIT-BUNDLE-V2",
                    "backend": backend,
                }
            )
            + "\n"
        )
        for row in rows:
            stream.write(json.dumps(row) + "\n")


def _tool() -> Path:
    return Path(__file__).resolve().parents[1] / "flows/tools/verify_cv32e40p_official_equivalence.py"


def _run(
    tmp_path: Path, *, bad_pc: bool = False, bad_cycle: bool = False
) -> subprocess.CompletedProcess[str]:
    reference = tmp_path / "reference.jsonl"
    official = tmp_path / "official.jsonl"
    log = tmp_path / "official.log"
    _write(reference, "cpp")
    _write(
        official,
        "official-cv32e40p-verilator",
        bad_pc=bad_pc,
        bad_cycle=bad_cycle,
    )
    log.write_text(
        "RESULT backend=official-cv32e40p-verilator cycles=29 commits=21 seconds=0.1 "
        "cycles_per_second=290 instructions_per_second=210\n",
        encoding="utf-8",
    )
    return subprocess.run(
        [
            sys.executable,
            str(_tool()),
            str(reference),
            str(official),
            "--official-result-log",
            str(log),
            "--iterations",
            "1",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )


def test_cv32e40p_official_verifier_accepts_control_flow(tmp_path: Path) -> None:
    result = _run(tmp_path)
    assert result.returncode == 0, result.stdout
    assert "retirements=21" in result.stdout


def test_cv32e40p_official_verifier_rejects_pc_drift(tmp_path: Path) -> None:
    result = _run(tmp_path, bad_pc=True)
    assert result.returncode != 0
    assert "control-flow mismatch" in result.stdout


def test_cv32e40p_official_verifier_rejects_cycle_drift(tmp_path: Path) -> None:
    result = _run(tmp_path, bad_cycle=True)
    assert result.returncode != 0
    assert "official final cycle" in result.stdout

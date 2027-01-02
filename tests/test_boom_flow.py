"""Static checks of the BOOM flow: script syntax, the design contract and the FIRRTL post-processing."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "flows" / "scripts"
SPEC = json.loads((ROOT / "designs" / "boom" / "spec.json").read_text())


@pytest.mark.parametrize("name", ["build_boom_fir.sh", "run_boom_bench_case.sh"])
def test_boom_script_has_valid_bash_syntax(name: str) -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPTS / name)], check=False).returncode == 0


def test_boom_spec_pins_the_design_sources() -> None:
    link = subprocess.run(
        ["git", "ls-files", "--stage", SPEC["source"]["submodule"]],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()
    assert link[:2] == ["160000", SPEC["source"]["upstream"].split("@")[1]]
    for path in SPEC["source"]["scalaSources"]:
        assert any((ROOT / path).rglob("*.scala")), path
    assert re.fullmatch(r"[0-9a-f]{64}", SPEC["expected"]["firSha256"])


def test_boom_spec_names_the_upstream_testbench() -> None:
    assert SPEC["source"]["upstreamTop"] == "freechips.rocketchip.system.TestHarness"
    assert SPEC["top"] == "TestHarness"
    # Fields build_rocket.sh reads from the contract of the design it builds.
    assert SPEC["expected"]["firSha256"]
    assert SPEC["fir2pyc"]["commonParams"]["--mem-reg-bank-cap"]


def test_bench_case_script_runs_the_rocket_flow_on_the_boom_design() -> None:
    text = (SCRIPTS / "run_boom_bench_case.sh").read_text()
    assert 'ROCKET_SPEC="${PYC_ROOT_DIR}/designs/boom/spec.json"' in text
    assert 'ROCKET_FIR="$(pyc_boom_fir)"' in text
    assert 'BENCH_CASE_DIR="boom_bench_case"' in text
    assert 'ROCKET_OUT="$(pyc_out_root)/boom/rocket"' in text
    assert "flows/scripts/run_rocket_bench_case.sh" in text


def test_strip_fir_removes_verification_statements(tmp_path: Path) -> None:
    src, dst = tmp_path / "in.fir", tmp_path / "out.fir"
    src.write_text(
        "circuit top :\n"
        "  module top :\n"
        "    wire x : UInt<8>\n"
        "    when x :\n"
        "      printf(clock, UInt<1>(1), \"%x\\n\", x) @[a.scala 1:1]\n"
        "      assert(clock, x, UInt<1>(\"h1\")) @[a.scala 2:2]\n"
        "      x <= UInt<8>(0) @[a.scala 3:3]\n"
        "    wire y : UInt<8>\n"
        "    node n = x @[a.scala 4:4]\n"
        "\n"
    )
    subprocess.run(["python3", str(ROOT / "designs/boom/scripts/strip_fir.py"), str(src), str(dst)], check=True)
    lines = dst.read_text().splitlines()
    assert lines == [
        "circuit top :", "  module top :", "    wire x : UInt<8>", "    when x :",
        "      x <= UInt<8>(0) @[a.scala 3:3]",
        "    wire y : UInt<8>", "    node n = x @[a.scala 4:4]", "",
    ]

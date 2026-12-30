"""Static checks of the imported-BOOM flow: script syntax, tool behaviour and suite images."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "flows" / "scripts"
BOOM_TOOLS = ROOT / "designs" / "boom" / "tools"
SPEC = json.loads((ROOT / "designs" / "boom" / "spec.json").read_text())
PROGRAMS = ROOT / "designs" / "boom" / "programs" / "soc"
SUITE = (
    "t_smoke t_alu t_mem b_towers b_multiply b_median b_vvadd b_qsort b_rsort "
    "b_memcpy b_matmul b_dhrystone b_coremark"
).split()


@pytest.mark.parametrize(
    "name",
    ["build_boom_fir.sh", "build_boom.sh", "build_boom_verilog.sh", "build_boom_gold.sh",
     "run_boom_suite.sh", "compare_boom_results.sh"],
)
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


@pytest.mark.parametrize("name", SUITE)
def test_suite_image_is_one_hex_word_per_line(name: str) -> None:
    lines = [line.strip() for line in (PROGRAMS / f"{name}.hex").read_text().splitlines() if line.strip()]
    assert lines[0] == "@0"
    for line in lines[1:]:
        int(line, 16)


def _checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_instance_result_types", BOOM_TOOLS / "check_instance_result_types.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check(tmp_path: Path, call_result_type: str) -> int:
    mlir = tmp_path / "model.mlir"
    mlir.write_text(
        "  func.func @child(%a: i8) -> i1 attributes {}\n"
        f'  %r = pyc.instance %a {{callee = @child, name = "u"}} : (i8) -> {call_result_type}\n',
        encoding="utf-8",
    )
    return _checker().main(str(mlir))


def test_instance_result_type_check_accepts_the_callee_signature(tmp_path: Path) -> None:
    assert _check(tmp_path, "i1") == 0


def test_instance_result_type_check_rejects_a_mismatch(tmp_path: Path) -> None:
    assert _check(tmp_path, "i8") == 1

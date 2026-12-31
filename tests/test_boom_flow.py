"""Static checks of the imported-BOOM flow: script syntax, tool behaviour and the bench image adapter."""

from __future__ import annotations

import importlib.util
import json
import re
import struct
import subprocess
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "flows" / "scripts"
BOOM_TOOLS = ROOT / "designs" / "boom" / "tools"
SPEC = json.loads((ROOT / "designs" / "boom" / "spec.json").read_text())


@pytest.mark.parametrize(
    "name",
    ["build_boom_fir.sh", "build_boom.sh", "build_boom_verilog.sh", "build_boom_gold.sh",
     "run_boom_bench_case.sh"],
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


def _bench_image() -> ModuleType:
    spec = importlib.util.spec_from_file_location("bench_image", BOOM_TOOLS / "bench_image.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bench_image_moves_dhrystone_to_the_halt_address(tmp_path: Path) -> None:
    image = bytearray(0x8000)
    struct.pack_into("<I", image, 0x100, 0x60000737)   # lui t1,0x60000
    struct.pack_into("<I", image, 0x10C, 0x00100073)   # ebreak
    module = _bench_image()
    src, dst = tmp_path / "bench.img", tmp_path / "bench.hex"
    src.write_bytes(image)
    module.convert(src, dst)
    lines = dst.read_text().splitlines()
    assert lines[0] == "@0"
    words = [int(line, 16) for line in lines[1:]]
    assert words[0x100 // 8] & 0xFFFFFFFF == 0x80010737          # lui t1,0x80010
    assert words[0x10C // 8] >> 32 == module.jal(0x8000010C, 0x80007F00)
    assert module.jal(0x8000010C, 0x80007F00) & 0x7F == 0x6F     # jal x0, __halt_ok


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

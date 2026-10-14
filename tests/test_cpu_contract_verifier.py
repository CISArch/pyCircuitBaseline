from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest


INPUTS = [
    ("clk", "!pyc.clock"),
    ("rst", "!pyc.reset"),
    ("boot_addr_i", "i32"),
    ("fetch_enable_i", "i1"),
    ("instr_gnt_i", "i1"),
    ("instr_rvalid_i", "i1"),
    ("instr_rdata_i", "i32"),
    ("instr_err_i", "i1"),
    ("data_gnt_i", "i1"),
    ("data_rvalid_i", "i1"),
    ("data_rdata_i", "i32"),
    ("data_err_i", "i1"),
    ("irq_software_i", "i1"),
    ("irq_timer_i", "i1"),
    ("irq_external_i", "i1"),
]

RESULTS = [
    ("instr_req_o", "i1"),
    ("instr_addr_o", "i32"),
    ("data_req_o", "i1"),
    ("data_we_o", "i1"),
    ("data_be_o", "i4"),
    ("data_addr_o", "i32"),
    ("data_wdata_o", "i32"),
    ("commit_valid", "i1"),
    ("commit_order", "i64"),
    ("commit_pc", "i32"),
    ("commit_insn", "i32"),
    ("commit_len", "i3"),
    ("commit_next_pc", "i32"),
    ("wb_valid", "i1"),
    ("wb_rd", "i5"),
    ("wb_data", "i32"),
    ("mem_valid", "i1"),
    ("mem_is_store", "i1"),
    ("mem_addr", "i32"),
    ("mem_wdata", "i32"),
    ("mem_rdata", "i32"),
    ("mem_size", "i3"),
    ("mem_rmask", "i4"),
    ("mem_wmask", "i4"),
    ("trap_valid", "i1"),
    ("trap_cause", "i32"),
    ("cycle_count", "i64"),
]

CONFIG = {
    "branch_predictor": False,
    "branch_target_alu": False,
    "debug_trigger": False,
    "icache": False,
    "pmp": False,
    "rv32e": False,
    "rv32m": "fast",
    "rv32zc": "zca",
    "secure": False,
    "writeback_stage": False,
}

IBEX_MAXPERF_CONFIG = {
    **CONFIG,
    "branch_target_alu": True,
    "rv32m": "single-cycle",
    "rv32zc": "zca_zcb_zcmp",
    "writeback_stage": True,
}

CV32E40P_CONFIG = {
    "corev_pulp": False,
    "fpu": False,
    "pmp": False,
    "pulp_cluster": False,
    "rv32c": True,
    "rv32m": "single-cycle-mul",
    "zfinx": False,
}

CPU_ATTRS = {
    "pyc.cpu.contract": "PYC-CPU-BASELINE-V1",
    "pyc.cpu.baseline": "ibex-small",
    "pyc.cpu.isa": "rv32imc_zicsr",
    "pyc.cpu.microarch": "2stage-inorder-single-issue",
    "pyc.cpu.commit_schema": "LC-COMMIT-BUNDLE-V2",
    "pyc.cpu.commit_observation": "xfer",
    "pyc.cpu.instr_protocol": "ibex-simple-v1",
    "pyc.cpu.data_protocol": "ibex-simple-v1",
    "pyc.cpu.config": json.dumps(CONFIG, sort_keys=True, separators=(",", ":")),
}


def _profile_attrs(
    baseline: str,
    microarch: str,
    protocol: str,
    config: dict[str, object],
) -> dict[str, str]:
    return {
        **CPU_ATTRS,
        "pyc.cpu.baseline": baseline,
        "pyc.cpu.microarch": microarch,
        "pyc.cpu.instr_protocol": protocol,
        "pyc.cpu.data_protocol": protocol,
        "pyc.cpu.config": json.dumps(config, sort_keys=True, separators=(",", ":")),
    }


IBEX_MAXPERF_ATTRS = _profile_attrs(
    "ibex-maxperf",
    "3stage-inorder-single-issue",
    "ibex-simple-v1",
    IBEX_MAXPERF_CONFIG,
)

CV32E40P_ATTRS = _profile_attrs(
    "cv32e40p",
    "4stage-inorder-single-issue",
    "obi-v1",
    CV32E40P_CONFIG,
)

METRICS = {
    "ast_node_count": 0,
    "collection_count": 0,
    "collection_instance_count": 0,
    "estimated_inline_cost": 0,
    "hardware_call_count": 0,
    "instance_count": 0,
    "loop_count": 0,
    "module_call_count": 0,
    "module_family_collection_count": 0,
    "repeat_pressure": 0,
    "repeated_body_clusters": [],
    "source_loc": 0,
    "state_alloc_count": 0,
    "state_call_count": 0,
}


def _quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=True)


def _array(values: list[str]) -> str:
    return "[" + ", ".join(_quoted(value) for value in values) + "]"


def _module(
    *,
    cpu_attrs: dict[str, str] | None = None,
    inputs: list[tuple[str, str]] | None = None,
    results: list[tuple[str, str]] | None = None,
) -> str:
    input_ports = list(INPUTS if inputs is None else inputs)
    result_ports = list(RESULTS if results is None else results)
    attrs: dict[str, str] = {
        "arg_names": _array([name for name, _ in input_ports]),
        "result_names": _array([name for name, _ in result_ports]),
        "pyc.kind": _quoted("module"),
        "pyc.inline": _quoted("false"),
        "pyc.params": _quoted("{}"),
        "pyc.base": _quoted("core"),
        "pyc.struct.metrics": _quoted(json.dumps(METRICS, sort_keys=True, separators=(",", ":"))),
        "pyc.struct.collections": _quoted("[]"),
        "pyc.value_params": "[]",
        "pyc.value_param_types": "[]",
    }
    for name, value in (CPU_ATTRS if cpu_attrs is None else cpu_attrs).items():
        attrs[name] = _quoted(value)

    args = ", ".join(f"%{name}: {ty}" for name, ty in input_ports)
    result_types = ", ".join(ty for _, ty in result_ports)
    attr_text = ", ".join(f"{name} = {value}" for name, value in attrs.items())
    return (
        'module attributes {pyc.top = @core, pyc.frontend.contract = "pycircuit"} {\n'
        f"  func.func private @core({args}) -> ({result_types}) attributes {{{attr_text}}}\n"
        "}\n"
    )


@pytest.fixture(scope="module")
def pycc() -> Path:
    root = Path(__file__).resolve().parents[1]
    candidates = [
        Path(os.environ["PYCC"]) if os.environ.get("PYCC") else None,
        root / ".pycircuit_out" / "toolchain" / "install" / "bin" / "pycc",
        root / "build" / "bin" / "pycc",
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
    pytest.skip("pycc not found; set PYCC or build the toolchain")


def _run(pycc: Path, tmp_path: Path, text: str) -> subprocess.CompletedProcess[str]:
    source = tmp_path / "cpu_contract.pyc"
    source.write_text(text, encoding="utf-8")
    env = os.environ.copy()
    bundled_lib = pycc.resolve().parent.parent / "lib"
    if bundled_lib.is_dir():
        old_library_path = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = str(bundled_lib) + (os.pathsep + old_library_path if old_library_path else "")
    return subprocess.run(
        [
            str(pycc),
            str(source),
            "--emit=none",
            "--inline-policy=off",
            "--hierarchy-policy=instantiate",
        ],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )


def test_cpu_contract_accepts_canonical_ibex_small(pycc: Path, tmp_path: Path) -> None:
    result = _run(pycc, tmp_path, _module())
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("attrs", [IBEX_MAXPERF_ATTRS, CV32E40P_ATTRS])
def test_cpu_contract_accepts_expansion_profiles(
    pycc: Path, tmp_path: Path, attrs: dict[str, str]
) -> None:
    result = _run(pycc, tmp_path, _module(cpu_attrs=attrs))
    assert result.returncode == 0, result.stderr


def test_cpu_contract_is_opt_in(pycc: Path, tmp_path: Path) -> None:
    result = _run(pycc, tmp_path, _module(cpu_attrs={}))
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("change", "expected_code"),
    [
        ({"pyc.cpu.contract": "PYC-CPU-BASELINE-V0"}, "PYC800"),
        ({"pyc.cpu.baseline": None}, "PYC801"),
        ({"pyc.cpu.baseline": "rocket"}, "PYC805"),
        ({"pyc.cpu.commit_observation": "enqueue"}, "PYC802"),
        ({"pyc.cpu.config": "{broken"}, "PYC806"),
        (
            {
                "pyc.cpu.config": json.dumps(
                    {**CONFIG, "branch_predictor": True}, sort_keys=True, separators=(",", ":")
                )
            },
            "PYC807",
        ),
    ],
)
def test_cpu_contract_rejects_bad_metadata(
    pycc: Path,
    tmp_path: Path,
    change: dict[str, str | None],
    expected_code: str,
) -> None:
    attrs = dict(CPU_ATTRS)
    for name, value in change.items():
        if value is None:
            attrs.pop(name)
        else:
            attrs[name] = value
    result = _run(pycc, tmp_path, _module(cpu_attrs=attrs))
    assert result.returncode != 0, result.stderr
    assert expected_code in result.stderr, result.stderr


def test_cpu_contract_rejects_missing_commit_port(pycc: Path, tmp_path: Path) -> None:
    results = [port for port in RESULTS if port[0] != "commit_valid"]
    result = _run(pycc, tmp_path, _module(results=results))
    assert result.returncode != 0, result.stderr
    assert "PYC803" in result.stderr, result.stderr
    assert "commit_valid" in result.stderr, result.stderr


def test_cpu_contract_rejects_wrong_commit_width(pycc: Path, tmp_path: Path) -> None:
    results = [(name, "i32" if name == "commit_order" else ty) for name, ty in RESULTS]
    result = _run(pycc, tmp_path, _module(results=results))
    assert result.returncode != 0, result.stderr
    assert "PYC808" in result.stderr, result.stderr
    assert "commit_order" in result.stderr, result.stderr


@pytest.mark.parametrize(
    ("attrs", "field", "bad_value"),
    [
        (IBEX_MAXPERF_ATTRS, "writeback_stage", False),
        (CV32E40P_ATTRS, "rv32m", "fast"),
    ],
)
def test_cpu_contract_rejects_profile_config_drift(
    pycc: Path,
    tmp_path: Path,
    attrs: dict[str, str],
    field: str,
    bad_value: object,
) -> None:
    changed = dict(attrs)
    config = json.loads(changed["pyc.cpu.config"])
    config[field] = bad_value
    changed["pyc.cpu.config"] = json.dumps(config, sort_keys=True, separators=(",", ":"))
    result = _run(pycc, tmp_path, _module(cpu_attrs=changed))
    assert result.returncode != 0, result.stderr
    assert "PYC807" in result.stderr, result.stderr
    assert field in result.stderr, result.stderr

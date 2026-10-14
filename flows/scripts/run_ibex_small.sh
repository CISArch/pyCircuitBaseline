#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc

baseline_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)}"
program="${PYC_IBEX_PROGRAM:-rv32i_smoke}"
out_dir="$(pyc_out_root)/baselines/ibex-small/${run_id}"
program_out="$(pyc_out_root)/ibex-small/programs"
cpp_dir="${out_dir}/cpp"
verilog_dir="${out_dir}/verilog"
verilator_dir="${out_dir}/verilator"
pyc_file="${out_dir}/ibex_small.pyc"
cpp_exe="${out_dir}/ibex_small_cpp"
verilator_exe="${verilator_dir}/ibex_small_verilator"
cpp_trace="${out_dir}/${program}.cpp.jsonl"
verilog_trace="${out_dir}/${program}.verilog.jsonl"
logic_depth="${PYC_IBEX_LOGIC_DEPTH:-1024}"
iterations="${PYC_IBEX_ITERATIONS:-0}"
if [[ "${program}" == "perf_mix" && "${iterations}" == "0" ]]; then
  iterations=64
fi

mkdir -p "${out_dir}" "${cpp_dir}" "${verilog_dir}" "${verilator_dir}"

pyc_log "Ibex-small run-id=${run_id} program=${program}"
PYC_IBEX_PROGRAM_OUT="${program_out}" bash "${baseline_dir}/tools/build_programs.sh"

PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
  python3 -m pycircuit.cli emit "${baseline_dir}/ibex_small.py" -o "${pyc_file}"

"${PYCC}" "${pyc_file}" --emit=cpp --out-dir="${cpp_dir}" \
  --logic-depth="${logic_depth}" --profile-json="${out_dir}/cpp_compile_profile.json"
"${PYCC}" "${pyc_file}" --emit=verilog --out-dir="${verilog_dir}" \
  --logic-depth="${logic_depth}" --profile-json="${out_dir}/verilog_compile_profile.json"

python3 "${PYC_ROOT_DIR}/flows/tools/build_cpp_manifest.py" \
  --manifest "${cpp_dir}/cpp_compile_manifest.json" \
  --tb "${baseline_dir}/tb/tb_cpp.cpp" \
  --out "${cpp_exe}" --profile release --jobs "${PYC_SIM_JOBS:-8}" \
  --extra-include "${cpp_dir}" --extra-include "${baseline_dir}/tb"

verilator_bin="${VERILATOR:-$(command -v verilator || true)}"
[[ -n "${verilator_bin}" ]] || pyc_die "missing verilator"
"${verilator_bin}" --cc --exe --build --top-module ibex_small \
  -Wno-fatal -O3 -j "${PYC_SIM_JOBS:-8}" \
  --Mdir "${verilator_dir}" \
  "${verilog_dir}/ibex_small.v" "${verilog_dir}/pyc_primitives.v" \
  "${baseline_dir}/tb/tb_verilator.cpp" \
  -CFLAGS "-std=c++17 -O2 -I${baseline_dir}/tb" \
  -o ibex_small_verilator

image="${program_out}/${program}.memh"
"${cpp_exe}" --image "${image}" --trace "${cpp_trace}" \
  --max-cycles "${PYC_IBEX_MAX_CYCLES:-10000}" \
  --iterations "${iterations}" \
  --expected-trap-cause "${PYC_IBEX_EXPECTED_TRAP_CAUSE:-3}" | tee "${out_dir}/cpp_run.log"
"${verilator_exe}" --image "${image}" --trace "${verilog_trace}" \
  --max-cycles "${PYC_IBEX_MAX_CYCLES:-10000}" \
  --iterations "${iterations}" \
  --expected-trap-cause "${PYC_IBEX_EXPECTED_TRAP_CAUSE:-3}" | tee "${out_dir}/verilog_run.log"

python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
  "${cpp_trace}" "${verilog_trace}" \
  --dump-dir "${out_dir}/dfx" --summary "${out_dir}/equivalence_summary.json"

if [[ "${program}" == "rv32m_smoke" ]]; then
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_m.py" \
    "${cpp_trace}" --require-complete --summary "${out_dir}/rv32m_cpp_summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_m.py" \
    "${verilog_trace}" --require-complete --summary "${out_dir}/rv32m_verilog_summary.json"
fi

if [[ "${program}" == "zicsr_smoke" ]]; then
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-complete \
      --summary "${out_dir}/zicsr_${backend}_summary.json"
  done
elif [[ "${program}" == "zicsr_illegal" ]]; then
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-illegal-write \
      --summary "${out_dir}/zicsr_${backend}_summary.json"
  done
fi

if [[ "${program}" == "zca_smoke" ]]; then
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-complete \
      --summary "${out_dir}/zca_${backend}_summary.json"
  done
elif [[ "${program}" == "zca_illegal" ]]; then
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-illegal \
      --summary "${out_dir}/zca_${backend}_summary.json"
  done
fi

if [[ "${program}" == "perf_mix" ]]; then
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_perf.py" \
      "${out_dir}/${program}.${backend}.jsonl" --iterations "${iterations}" \
      --summary "${out_dir}/perf_mix_${backend}_summary.json"
  done
fi

perf_iterations="${PYC_IBEX_PERF_ITERATIONS:-0}"
perf_repeats="${PYC_IBEX_PERF_REPEATS:-5}"
if (( perf_iterations > 0 )); then
  (( perf_repeats > 0 )) || pyc_die "PYC_IBEX_PERF_REPEATS must be positive"
  perf_max_cycles="${PYC_IBEX_PERF_MAX_CYCLES:-100000000}"
  for backend in cpp verilog; do
    if [[ "${backend}" == "cpp" ]]; then
      perf_exe="${cpp_exe}"
    else
      perf_exe="${verilator_exe}"
    fi
    for (( trial = 1; trial <= perf_repeats; ++trial )); do
      "${perf_exe}" --image "${image}" --no-trace \
        --iterations "${perf_iterations}" --max-cycles "${perf_max_cycles}" \
        --expected-trap-cause "${PYC_IBEX_EXPECTED_TRAP_CAUSE:-3}" \
        | tee "${out_dir}/perf_${backend}_${trial}.log"
    done
  done
  python3 - "${out_dir}" "${perf_iterations}" "${perf_repeats}" <<'PY'
import json
import re
import statistics
import sys
from pathlib import Path

out = Path(sys.argv[1])
iterations = int(sys.argv[2])
repeats = int(sys.argv[3])
pattern = re.compile(
    r"RESULT backend=(\S+) cycles=(\d+) commits=(\d+) seconds=([0-9.]+) "
    r"cycles_per_second=([0-9.]+) instructions_per_second=([0-9.]+)"
)
summary = {"status": "pass", "iterations": iterations, "repeats": repeats, "backends": {}}
for backend in ("cpp", "verilog"):
    trials = []
    for trial in range(1, repeats + 1):
        text = (out / f"perf_{backend}_{trial}.log").read_text(encoding="utf-8")
        match = pattern.search(text)
        if not match:
            raise SystemExit(f"missing RESULT in perf_{backend}_{trial}.log")
        trials.append(
            {
                "cycles": int(match.group(2)),
                "commits": int(match.group(3)),
                "seconds": float(match.group(4)),
                "cycles_per_second": float(match.group(5)),
                "instructions_per_second": float(match.group(6)),
            }
        )
    if len({(row["cycles"], row["commits"]) for row in trials}) != 1:
        raise SystemExit(f"non-deterministic cycle/commit counts for {backend}")
    expected_cycles = 30 * iterations + 29
    expected_commits = 9 * iterations + 12
    if trials[0]["cycles"] != expected_cycles or trials[0]["commits"] != expected_commits:
        raise SystemExit(
            f"perf_mix contract mismatch for {backend}: "
            f"cycles={trials[0]['cycles']} expected={expected_cycles}, "
            f"commits={trials[0]['commits']} expected={expected_commits}"
        )
    summary["backends"][backend] = {
        "cycles": trials[0]["cycles"],
        "commits": trials[0]["commits"],
        "cycles_per_second_median": statistics.median(row["cycles_per_second"] for row in trials),
        "cycles_per_second_min": min(row["cycles_per_second"] for row in trials),
        "cycles_per_second_max": max(row["cycles_per_second"] for row in trials),
        "instructions_per_second_median": statistics.median(
            row["instructions_per_second"] for row in trials
        ),
        "trials": trials,
    }
(out / "performance_summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(out / "performance_summary.json")
PY
fi

python3 - "${out_dir}" "${program}" <<'PY'
import json
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
program = sys.argv[2]
result = {"run_id": out.name, "program": program, "status": "pass", "backends": {}}
for backend in ("cpp", "verilog"):
    text = (out / f"{backend}_run.log").read_text(encoding="utf-8")
    match = re.search(
        r"RESULT backend=\S+ cycles=(\d+) commits=(\d+) seconds=([0-9.]+) "
        r"cycles_per_second=([0-9.]+) instructions_per_second=([0-9.]+)",
        text,
    )
    if not match:
        raise SystemExit(f"missing RESULT line in {backend}_run.log")
    result["backends"][backend] = {
        "cycles": int(match.group(1)),
        "commits": int(match.group(2)),
        "seconds": float(match.group(3)),
        "cycles_per_second": float(match.group(4)),
        "instructions_per_second": float(match.group(5)),
    }
result["equivalence"] = json.loads((out / "equivalence_summary.json").read_text(encoding="utf-8"))
performance_summary = out / "performance_summary.json"
if performance_summary.is_file():
    result["performance"] = json.loads(performance_summary.read_text(encoding="utf-8"))
for backend in ("cpp", "verilog"):
    rv32m_summary = out / f"rv32m_{backend}_summary.json"
    if rv32m_summary.is_file():
        result.setdefault("rv32m", {})[backend] = json.loads(rv32m_summary.read_text(encoding="utf-8"))
    zicsr_summary = out / f"zicsr_{backend}_summary.json"
    if zicsr_summary.is_file():
        result.setdefault("zicsr", {})[backend] = json.loads(zicsr_summary.read_text(encoding="utf-8"))
    zca_summary = out / f"zca_{backend}_summary.json"
    if zca_summary.is_file():
        result.setdefault("zca", {})[backend] = json.loads(zca_summary.read_text(encoding="utf-8"))
    perf_mix_summary = out / f"perf_mix_{backend}_summary.json"
    if perf_mix_summary.is_file():
        result.setdefault("perf_mix", {})[backend] = json.loads(
            perf_mix_summary.read_text(encoding="utf-8")
        )
(out / "summary.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(out / "summary.json")
PY

pyc_log "Ibex-small dual-backend gate passed: ${out_dir}/summary.json"

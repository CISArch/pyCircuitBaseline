#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc

baseline_dir="${PYC_ROOT_DIR}/designs/baselines/cv32e40p"
shared_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-cv32e40p}"
program="${PYC_CV32E40P_PROGRAM:-perf_mix}"
iterations="${PYC_CV32E40P_ITERATIONS:-0}"
if [[ "${program}" == "perf_mix" && "${iterations}" == "0" ]]; then
  iterations=64
fi
out_dir="$(pyc_out_root)/baselines/cv32e40p/${run_id}"
program_out="$(pyc_out_root)/cv32e40p/programs"
cpp_dir="${out_dir}/cpp"
verilog_dir="${out_dir}/verilog"
verilator_dir="${out_dir}/verilator"
cpp_exe="${out_dir}/cv32e40p_cpp"
verilator_exe="${verilator_dir}/cv32e40p_verilator"
cpp_trace="${out_dir}/${program}.cpp.jsonl"
verilog_trace="${out_dir}/${program}.verilog.jsonl"

mkdir -p "${out_dir}" "${cpp_dir}" "${verilog_dir}" "${verilator_dir}"
PYC_IBEX_PROGRAM_OUT="${program_out}" bash "${shared_dir}/tools/build_programs.sh" \
  >"${out_dir}/program_build.log"

PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
  python3 -m pycircuit.cli emit "${baseline_dir}/cv32e40p.py" \
  -o "${out_dir}/cv32e40p.pyc"
"${PYCC}" "${out_dir}/cv32e40p.pyc" --emit=cpp --out-dir="${cpp_dir}" \
  --logic-depth="${PYC_CV32E40P_LOGIC_DEPTH:-1024}" \
  --profile-json="${out_dir}/cpp_compile_profile.json"
"${PYCC}" "${out_dir}/cv32e40p.pyc" --emit=verilog --out-dir="${verilog_dir}" \
  --logic-depth="${PYC_CV32E40P_LOGIC_DEPTH:-1024}" \
  --profile-json="${out_dir}/verilog_compile_profile.json"

python3 "${PYC_ROOT_DIR}/flows/tools/build_cpp_manifest.py" \
  --manifest "${cpp_dir}/cpp_compile_manifest.json" \
  --tb "${baseline_dir}/tb/tb_cpp.cpp" --out "${cpp_exe}" \
  --profile release --jobs "${PYC_SIM_JOBS:-8}" \
  --extra-include "${cpp_dir}" --extra-include "${shared_dir}/tb"

verilator_bin="${VERILATOR:-$(command -v verilator || true)}"
[[ -n "${verilator_bin}" ]] || pyc_die "missing verilator"
"${verilator_bin}" --cc --exe --build --top-module cv32e40p \
  -Wno-fatal -O3 -j "${PYC_SIM_JOBS:-8}" --Mdir "${verilator_dir}" \
  "${verilog_dir}/cv32e40p.v" "${verilog_dir}/pyc_primitives.v" \
  "${baseline_dir}/tb/tb_verilator.cpp" \
  -CFLAGS "-std=c++17 -O2 -I${shared_dir}/tb" -o cv32e40p_verilator

image="${program_out}/${program}.memh"
common_args=(--image "${image}" --max-cycles "${PYC_CV32E40P_MAX_CYCLES:-1000000}"
  --iterations "${iterations}" --expected-trap-cause "${PYC_CV32E40P_TRAP_CAUSE:-3}")
"${cpp_exe}" "${common_args[@]}" --trace "${cpp_trace}" | tee "${out_dir}/cpp_run.log"
"${verilator_exe}" "${common_args[@]}" --trace "${verilog_trace}" \
  | tee "${out_dir}/verilog_run.log"

python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
  "${cpp_trace}" "${verilog_trace}" --reference-backend cpp \
  --candidate-backend verilog --dump-dir "${out_dir}/dfx" \
  --summary "${out_dir}/equivalence_summary.json"

case "${program}" in
rv32m_smoke)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_m.py" \
      "${out_dir}/${program}.${backend}.jsonl" --profile cv32e40p \
      --require-complete --summary "${out_dir}/rv32m_${backend}_summary.json"
  done
  ;;
zicsr_smoke)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
      "${out_dir}/${program}.${backend}.jsonl" --profile cv32e40p \
      --require-complete --summary "${out_dir}/zicsr_${backend}_summary.json"
  done
  ;;
zicsr_illegal)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
      "${out_dir}/${program}.${backend}.jsonl" --profile cv32e40p \
      --require-illegal-write --summary "${out_dir}/zicsr_${backend}_summary.json"
  done
  ;;
zca_smoke)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-complete \
      --summary "${out_dir}/zca_${backend}_summary.json"
  done
  ;;
zca_illegal)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
      "${out_dir}/${program}.${backend}.jsonl" --require-illegal \
      --summary "${out_dir}/zca_${backend}_summary.json"
  done
  ;;
perf_mix)
  for backend in cpp verilog; do
    python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_perf.py" \
      "${out_dir}/${program}.${backend}.jsonl" --profile cv32e40p \
      --iterations "${iterations}" --summary "${out_dir}/perf_${backend}_summary.json"
  done
  ;;
esac

python3 - "${out_dir}" "${program}" <<'PY'
import json
import re
import sys
from pathlib import Path

out = Path(sys.argv[1])
summary = {
    "status": "pass",
    "baseline": "cv32e40p",
    "program": sys.argv[2],
    "equivalence": json.loads((out / "equivalence_summary.json").read_text()),
    "backends": {},
}
pattern = re.compile(
    r"RESULT backend=(\S+) cycles=(\d+) commits=(\d+) seconds=([0-9.]+) "
    r"cycles_per_second=([0-9.]+) instructions_per_second=([0-9.]+)"
)
for backend in ("cpp", "verilog"):
    match = pattern.search((out / f"{backend}_run.log").read_text())
    if not match:
        raise SystemExit(f"missing RESULT for {backend}")
    summary["backends"][backend] = {
        "cycles": int(match.group(2)),
        "commits": int(match.group(3)),
        "seconds": float(match.group(4)),
        "cycles_per_second": float(match.group(5)),
        "instructions_per_second": float(match.group(6)),
    }
(out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
print(out / "summary.json")
PY

pyc_log "CV32E40P dual-backend gate passed: ${out_dir}/summary.json"

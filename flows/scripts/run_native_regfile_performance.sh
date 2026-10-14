#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

image="${PYC_NATIVE_RF_IMAGE:-pycircuit-llvm19:ssq-20260812}"
bench_cpu="${PYC_NATIVE_RF_BENCH_CPU:-}"
if [[ -n "${bench_cpu}" && ! "${bench_cpu}" =~ ^[0-9]+([,-][0-9]+)*$ ]]; then
  pyc_die "PYC_NATIVE_RF_BENCH_CPU must be a CPU number or cpuset list"
fi

if [[ "${PYC_NATIVE_RF_IN_CONTAINER:-0}" != "1" ]]; then
  command -v docker >/dev/null 2>&1 || pyc_die "missing docker"
  docker_args=(
    run --rm --user "$(id -u):$(id -g)"
    -v "${PYC_ROOT_DIR}:${PYC_ROOT_DIR}" -w "${PYC_ROOT_DIR}"
    -e PYC_NATIVE_RF_IN_CONTAINER=1
    -e "PYC_NATIVE_RF_IMAGE=${image}"
    -e "PYC_NATIVE_RF_BENCH_CPU=${bench_cpu}"
    -e "PYC_GATE_RUN_ID=${PYC_GATE_RUN_ID:-}"
    -e "PYC_NATIVE_RF_CYCLES=${PYC_NATIVE_RF_CYCLES:-500000}"
    -e "PYC_NATIVE_RF_REPEATS=${PYC_NATIVE_RF_REPEATS:-5}"
    -e "PYC_NATIVE_RF_VERIFY_CYCLES=${PYC_NATIVE_RF_VERIFY_CYCLES:-8192}"
    -e "PYC_NATIVE_RF_WARMUP_CYCLES=${PYC_NATIVE_RF_WARMUP_CYCLES:-4096}"
    -e "PYC_NATIVE_RF_STIMULUS_PERIOD=${PYC_NATIVE_RF_STIMULUS_PERIOD:-4096}"
    -e "PYC_NATIVE_RF_MINIMUM_RATIO=${PYC_NATIVE_RF_MINIMUM_RATIO:-10}"
    -e "PYC_SIM_JOBS=${PYC_SIM_JOBS:-8}"
  )
  if [[ -n "${bench_cpu}" ]]; then
    docker_args+=(--cpuset-cpus "${bench_cpu}")
  fi
  docker "${docker_args[@]}" "${image}" bash "$0"
  exit $?
fi

pyc_find_pycc
source_dir="${PYC_ROOT_DIR}/designs/XiangShan-pyc/backend/regfile"
entry="${source_dir}/perf_entry.py"
harness="${source_dir}/regfile_perf_bench.cpp"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-native-regfile}"
out_dir="$(pyc_out_root)/perf/native-regfile/${run_id}"
pyc_file="${out_dir}/regfile.pyc"
split_dir="${out_dir}/cpp-split-module"
cpp_dir="${out_dir}/cpp-inline"
verilog_dir="${out_dir}/verilog"
verilator_model_dir="${out_dir}/verilator-model"
exe="${out_dir}/regfile_perf_bench"
verilator_exe="${verilator_model_dir}/regfile_verilator"
cycles="${PYC_NATIVE_RF_CYCLES:-500000}"
repeats="${PYC_NATIVE_RF_REPEATS:-5}"
verify_cycles="${PYC_NATIVE_RF_VERIFY_CYCLES:-8192}"
warmup_cycles="${PYC_NATIVE_RF_WARMUP_CYCLES:-4096}"
stimulus_period="${PYC_NATIVE_RF_STIMULUS_PERIOD:-4096}"
minimum_ratio="${PYC_NATIVE_RF_MINIMUM_RATIO:-10}"

for value in "${cycles}" "${repeats}" "${verify_cycles}" "${stimulus_period}"; do
  [[ "${value}" =~ ^[1-9][0-9]*$ ]] || pyc_die "cycle/repeat values must be positive integers"
done
[[ "${warmup_cycles}" =~ ^[0-9]+$ ]] || pyc_die "warmup cycles must be a non-negative integer"
[[ ! -e "${out_dir}" ]] || pyc_die "output directory already exists: ${out_dir}"
mkdir -p "${out_dir}" "${split_dir}" "${cpp_dir}" "${verilog_dir}" \
  "${verilator_model_dir}"

pyc_log "native XiangShan register-file run-id=${run_id}"
PYTHONPATH="$(pyc_pythonpath):${PYC_ROOT_DIR}/designs/XiangShan-pyc" \
PYTHONDONTWRITEBYTECODE=1 \
  python3 -m pycircuit.cli emit "${entry}" -o "${pyc_file}" \
  2>&1 | tee "${out_dir}/frontend_emit.log"

# Preserve the result of the project's normal split-C++ path.  On the current
# compiler this native example is rejected by PYC991/PYC992's predicted-cost
# gate; the monolithic header mode below is retained as an explicit diagnostic
# escape hatch, not silently substituted for the standard build contract.
set +e
"${PYCC}" "${pyc_file}" --emit=cpp --sim-mode=cpp-only \
  --cpp-split=module --logic-depth=512 --out-dir="${split_dir}" \
  >"${out_dir}/cpp_split.stdout" 2>"${out_dir}/cpp_split.stderr"
split_status=$?
set -e
echo "${split_status}" >"${out_dir}/cpp_split.exit_code"
if (( split_status == 0 )); then
  pyc_log "standard split C++ emission passed"
else
  pyc_warn "standard split C++ emission failed; see cpp_split.stderr"
fi

"${PYCC}" "${pyc_file}" --emit=cpp --sim-mode=cpp-only \
  --cpp-split=none --logic-depth=512 --out-dir="${cpp_dir}" \
  --profile-json="${out_dir}/cpp_inline_compile_profile.json" \
  2>&1 | tee "${out_dir}/cpp_inline_emit.log"

"${PYCC}" "${pyc_file}" --emit=verilog --logic-depth=512 \
  --out-dir="${verilog_dir}" \
  --profile-json="${out_dir}/verilog_compile_profile.json" \
  2>&1 | tee "${out_dir}/verilog_emit.log"

set +e
verilator --lint-only -Wall -Wno-fatal --top-module regfile \
  "${verilog_dir}/regfile.v" "${verilog_dir}/pyc_primitives.v" \
  >"${out_dir}/verilator_lint.log" 2>&1
lint_status=$?
set -e
echo "${lint_status}" >"${out_dir}/verilator_lint.exit_code"

verilator --cc --exe --build --top-module regfile -Wno-fatal -O3 \
  -j "${PYC_SIM_JOBS:-8}" --Mdir "${verilator_model_dir}" \
  "${verilog_dir}/regfile.v" "${verilog_dir}/pyc_primitives.v" \
  "${harness}" \
  -CFLAGS "-std=c++17 -O2 -DNDEBUG -DPYC_RF_VERILATOR -Wall -Wextra -Werror" \
  -o regfile_verilator >"${out_dir}/verilator_build.log" 2>&1
[[ -x "${verilator_exe}" ]] || pyc_die "missing generated Verilator model"

clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -Wno-unused-parameter -I"${cpp_dir}" -I"${PYC_TOOLCHAIN_ROOT}/include" \
  "${harness}" "${PYC_TOOLCHAIN_ROOT}/lib/libpyc4_runtime.a" -o "${exe}"

"${exe}" --model verify --verify-cycles "${verify_cycles}" \
  --stimulus-period "${stimulus_period}" | tee "${out_dir}/equivalence.log"
"${exe}" --model audit --stimulus-period "${stimulus_period}" \
  | tee "${out_dir}/semantic_audit.log"
grep -q '^VERIFY status=pass ' "${out_dir}/equivalence.log"
grep -Eq '^SEMANTIC_AUDIT status=(pass|defect-confirmed) ' \
  "${out_dir}/semantic_audit.log"

"${verilator_exe}" --model audit --stimulus-period "${stimulus_period}" \
  | tee "${out_dir}/verilator_semantic_audit.log"
grep -Eq '^SEMANTIC_AUDIT status=(pass|defect-confirmed) ' \
  "${out_dir}/verilator_semantic_audit.log"
set +e
"${verilator_exe}" --model verify --verify-cycles "${verify_cycles}" \
  --stimulus-period "${stimulus_period}" \
  >"${out_dir}/verilator_equivalence.log" 2>&1
verilator_equivalence_status=$?
set -e
echo "${verilator_equivalence_status}" \
  >"${out_dir}/verilator_equivalence.exit_code"
if (( verilator_equivalence_status == 0 )); then
  pyc_log "generated C++ and Verilator behavior agree with the handwritten oracle"
else
  pyc_warn "generated Verilator behavior differs; see verilator_equivalence.log"
fi

run_bench() {
  if [[ -n "${bench_cpu}" ]]; then
    taskset -c "${bench_cpu}" "$@"
  else
    "$@"
  fi
}

common=(--cycles "${cycles}" --warmup-cycles "${warmup_cycles}"
  --stimulus-period "${stimulus_period}")
run_bench "${exe}" --model generated "${common[@]}" >/dev/null
run_bench "${exe}" --model handwritten "${common[@]}" >/dev/null

models=(generated handwritten)
for ((trial = 1; trial <= repeats; ++trial)); do
  offset=$(( (trial - 1) % 2 ))
  for ((index = 0; index < 2; ++index)); do
    model="${models[$(( (index + offset) % 2 ))]}"
    run_bench "${exe}" --model "${model}" "${common[@]}" \
      | tee "${out_dir}/${model}_${trial}.log"
  done
done

python3 "${PYC_ROOT_DIR}/flows/tools/summarize_native_regfile_performance.py" \
  --log-dir "${out_dir}" --cycles "${cycles}" --repeats "${repeats}" \
  --minimum-ratio "${minimum_ratio}" \
  --summary "${out_dir}/performance_summary.json"

python3 - "${cpp_dir}/regfile.hpp" "${verilog_dir}/regfile.v" \
  "${cpp_dir}/compile_stats.json" "${out_dir}/structural_counts.json" <<'PY'
import json
import re
import sys
from pathlib import Path

header_path, verilog_path, stats_path, output_path = map(Path, sys.argv[1:])
header = header_path.read_text(encoding="utf-8")
verilog = verilog_path.read_text(encoding="utf-8")
stats = json.loads(stats_path.read_text(encoding="utf-8"))
equalities = header.count("pyc::cpp::eq<8>")
muxes = header.count("pyc::cpp::mux<")
primitive_nodes = equalities + muxes
result = {
    "configuration": {"entries": 224, "read_ports": 14, "write_ports": 8, "width": 64},
    "generated_cpp": {
        "bytes": header_path.stat().st_size,
        "lines": len(header.splitlines()),
        "eq_u8_calls": equalities,
        "mux_calls": muxes,
        "eq_plus_mux_per_comb": primitive_nodes,
        "next_assignments": header.count("__next ="),
    },
    "generated_verilog": {
        "bytes": verilog_path.stat().st_size,
        "lines": len(verilog.splitlines()),
        "r1_next_continuous_drivers": len(
            re.findall(r"^assign\s+\w*r1__next\s*=", verilog, re.MULTILINE)
        ),
    },
    "compile_stats": stats,
    "static_estimators": {
        "eq_plus_mux_twice_per_cycle": primitive_nodes * 2,
        "historical_compression_estimate": (primitive_nodes * 2) / (14 + 8),
        "behavior_exact_harness_estimate": (primitive_nodes * 2) / (14 * 2 + 1),
        "intended_harness_estimate": (primitive_nodes * 2) / (14 * 2 + 8),
    },
}
output_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY

{
  echo "git_commit=$(git -C "${PYC_ROOT_DIR}" rev-parse HEAD)"
  echo "docker_image=${image}"
  echo "benchmark_cpu=${bench_cpu:-unbound}"
  clang++ --version | sed -n '1p'
  verilator --version
  python3 --version
  lscpu | grep -E 'Model name|Socket\(s\)|Core\(s\)|Thread\(s\)|CPU max MHz'
} >"${out_dir}/environment.txt"
sha256sum "${pyc_file}" "${cpp_dir}/regfile.hpp" \
  "${verilog_dir}/regfile.v" "${exe}" "${verilator_exe}" \
  >"${out_dir}/artifact_sha256.txt"

pyc_log "native register-file performance PASS"
pyc_log "evidence: ${out_dir}"

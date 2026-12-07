#!/usr/bin/env bash
# RV32 benchmark case: build or reuse the per-core C++ and Verilator models,
# run one benchmark image on both backends, emit two AUTO_PERF_RESULT lines.
#
# Usage: run_rv32_bench_case.sh [--core <ibex_small|ibex_maxperf|cv32e40p>]
#          --bench <name> [--image PATH] [--max-cycles N]
#          [--signature-value N] [--expected-trap-cause N]
# --core defaults to $PYC_OPT_CORE (ibex_small if neither is set).
#
# The harness exit code is the correctness gate (signature at 0x404 and trap
# cause 3); a case passes only when both backends pass with equal cycles.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rv32bench] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: run_rv32_bench_case.sh [--core <ibex_small|ibex_maxperf|cv32e40p>] --bench <name>
         [--image PATH] [--max-cycles N] [--signature-value N]
         [--expected-trap-cause N]
         --core defaults to $PYC_OPT_CORE (ibex_small if neither is set)
EOF
}

core="${PYC_OPT_CORE:-ibex_small}"
bench=""
image=""
max_cycles="${PYC_OPT_RUN_MAX_CYCLES:-${PYC_RV32_MAX_CYCLES:-100000000}}"
signature_value=42
expected_trap_cause=3

need_value() {
  [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --core) need_value "$@"; core="$2"; shift 2;;
    --bench) need_value "$@"; bench="$2"; shift 2;;
    --image) need_value "$@"; image="$2"; shift 2;;
    --max-cycles) need_value "$@"; max_cycles="$2"; shift 2;;
    --signature-value) need_value "$@"; signature_value="$2"; shift 2;;
    --expected-trap-cause) need_value "$@"; expected_trap_cause="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done

[[ -n "${bench}" ]] || { usage; pyc_die "--bench is required"; }
case "${core}" in
  ibex_small|ibex_maxperf|cv32e40p) ;;
  *) usage; pyc_die "--core must be ibex_small, ibex_maxperf or cv32e40p";;
esac
[[ "${max_cycles}" =~ ^[0-9]+$ ]] || pyc_die "--max-cycles must be an integer"

repo_root="${PYC_ROOT_DIR}"
core_dir="${repo_root}/designs/${core}"
tb_dir="${core_dir}/tb"
harness_dir="${repo_root}/designs/ibex_small/tb"
[[ -f "${core_dir}/${core}.py" ]] || pyc_die "missing design entry: ${core_dir}/${core}.py"
[[ -f "${tb_dir}/tb_cpp.cpp" && -f "${tb_dir}/tb_verilator.cpp" ]] || pyc_die "missing tb sources under ${tb_dir}"
[[ -f "${harness_dir}/ibex_harness.hpp" ]] || pyc_die "missing harness header: ${harness_dir}/ibex_harness.hpp"

pyc_find_pycc

cache_root="$(pyc_out_root)/baselines/rv32bench/${core}"
model_dir="${cache_root}/model"
cpp_dir="${model_dir}/cpp"
verilog_dir="${model_dir}/verilog"
verilator_dir="${cache_root}/verilator"
cpp_exe="${model_dir}/${core}_cpp"
verilator_exe="${verilator_dir}/${core}_verilator"
log_dir="${cache_root}/logs"
cxx_opt="${PYC_OPT_CXX_OPT:--O3}"
verilator_opt="${PYC_OPT_VERILATOR_OPT:--O3}"
extra_pycc_args="${PYC_OPT_EXTRA_PYCC_ARGS:-}"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-${PYC_RV32_LOGIC_DEPTH:-1024}}"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
mkdir -p "${model_dir}" "${log_dir}"

emit_fail() {
  RV32_BENCH="${bench}" RV32_VERDICT="$1" python3 - <<'PY'
import json
import os
import sys

for backend in ("cpp", "verilator"):
    print("AUTO_PERF_RESULT " + json.dumps({
        "case": os.environ["RV32_BENCH"],
        "backend": backend,
        "status": "fail",
        "cycles": None,
        "seconds": None,
        "cycles_per_s": None,
        "verdict": os.environ["RV32_VERDICT"],
    }, separators=(",", ":")))
sys.exit(0)
PY
  exit 1
}

# Run one build step with output captured; show the log tail on failure.
run_step() {
  local name="$1"
  shift
  local log="${log_dir}/${name}.log"
  if ! "$@" >"${log}" 2>&1; then
    say "step failed: ${name} (log: ${log})"
    tail -n 30 "${log}" >&2
    return 1
  fi
  return 0
}

resolve_image() {
  if [[ -n "${image}" ]]; then
    [[ -f "${image}" ]] || pyc_die "image not found: ${image}"
    return 0
  fi
  local bench_dir="${repo_root}/designs/rv32_benchmarks"
  local build_script="${bench_dir}/build_bench.sh"
  [[ -f "${build_script}" ]] || pyc_die "missing ${build_script} (pass --image with a prebuilt image)"
  say "building benchmark image: ${bench}"
  if [[ -n "${RISCV_GCC:-}" ]]; then
    run_step "image-${bench}" env RISCV_GCC="${RISCV_GCC}" \
      bash "${build_script}" --bench "${bench}" || return 1
  else
    run_step "image-${bench}" bash "${build_script}" --bench "${bench}" || return 1
  fi
  local cand
  for cand in "${bench_dir}/build/${bench}.memh" "${bench_dir}/images/${bench}.memh" \
              "${bench_dir}/out/${bench}.memh" "${bench_dir}/${bench}.memh"; do
    if [[ -f "${cand}" ]]; then
      image="${cand}"
      return 0
    fi
  done
  image="$(find "${bench_dir}" -name "${bench}.memh" -type f 2>/dev/null | head -1)"
  [[ -n "${image}" ]] || pyc_die "benchmark image not found for ${bench} under ${bench_dir}"
}

build_models() {
  if [[ -f "${cache_root}/.build_ok" && -x "${cpp_exe}" && -x "${verilator_exe}" ]]; then
    say "reusing model build: ${cache_root}"
    return 0
  fi
  rm -rf "${model_dir}" "${verilator_dir}" "${cache_root}/.build_ok"
  mkdir -p "${model_dir}" "${verilator_dir}"

  (
    cd "${repo_root}" || exit 1
    run_step "emit-${core}" env PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
      python3 -m pycircuit.cli emit "${core_dir}/${core}.py" -o "${model_dir}/${core}.pyc"
  ) || return 1
  run_step "pycc-cpp-${core}" "${PYCC}" "${model_dir}/${core}.pyc" --emit=cpp \
    --out-dir="${cpp_dir}" --logic-depth="${logic_depth}" ${extra_pycc_args} \
    --profile-json="${model_dir}/cpp_profile.json" || return 1
  run_step "pycc-verilog-${core}" "${PYCC}" "${model_dir}/${core}.pyc" --emit=verilog \
    --out-dir="${verilog_dir}" --logic-depth="${logic_depth}" ${extra_pycc_args} \
    --profile-json="${model_dir}/verilog_profile.json" || return 1

  local manifest="${cpp_dir}/cpp_compile_manifest.json"
  [[ -f "${manifest}" ]] || { say "missing cpp manifest: ${manifest}"; return 1; }
  run_step "build-cpp-${core}" python3 "${repo_root}/flows/tools/build_cpp_manifest.py" \
    --manifest "${manifest}" --tb "${tb_dir}/tb_cpp.cpp" --out "${cpp_exe}" \
    --profile release --cxx-opt="${PYC_OPT_CXX_OPT:--O3}" --jobs "${jobs}" --cxx "${CXX:-g++}" \
    --extra-include "${cpp_dir}" --extra-include "${tb_dir}" \
    --extra-include "${harness_dir}" || return 1

  local verilator_bin="${VERILATOR:-$(command -v verilator || true)}"
  [[ -n "${verilator_bin}" ]] || { say "missing verilator"; return 1; }
  local v_top="${verilog_dir}/${core}.v"
  if [[ ! -f "${v_top}" ]]; then
    v_top="$(find "${verilog_dir}" -maxdepth 1 -name '*.v' ! -name 'pyc_primitives.v' 2>/dev/null | head -1)"
  fi
  [[ -n "${v_top}" && -f "${v_top}" ]] || { say "missing generated verilog under ${verilog_dir}"; return 1; }
  local prims="${verilog_dir}/pyc_primitives.v"
  [[ -f "${prims}" ]] || { say "missing ${prims}"; return 1; }
  run_step "build-verilator-${core}" "${verilator_bin}" --cc --exe --build \
    --top-module "${core}" -Wno-fatal ${verilator_opt} -j "${jobs}" --Mdir "${verilator_dir}" \
    "${v_top}" "${prims}" "${tb_dir}/tb_verilator.cpp" \
    -CFLAGS "-std=c++17 ${cxx_opt} -I${tb_dir} -I${harness_dir}" \
    -o "${core}_verilator" || return 1

  : >"${cache_root}/.build_ok"
}

resolve_image || emit_fail "image build failed: ${bench}"
build_models || emit_fail "model build failed: ${core}"

cpp_log="${log_dir}/${bench}.cpp.log"
vl_log="${log_dir}/${bench}.verilator.log"

say "running ${bench} on ${core} (max-cycles=${max_cycles})"
"${cpp_exe}" --image "${image}" --no-trace --iterations 0 \
  --max-cycles "${max_cycles}" --signature-value "${signature_value}" \
  --expected-trap-cause "${expected_trap_cause}" >"${cpp_log}" 2>&1
cpp_rc=$?

"${verilator_exe}" --image "${image}" --no-trace --iterations 0 \
  --max-cycles "${max_cycles}" --signature-value "${signature_value}" \
  --expected-trap-cause "${expected_trap_cause}" >"${vl_log}" 2>&1
vl_rc=$?

say "cpp rc=${cpp_rc} log=${cpp_log}"
say "verilator rc=${vl_rc} log=${vl_log}"
if (( cpp_rc != 0 )); then tail -n 30 "${cpp_log}" | sed 's/^/  cpp| /' >&2; fi
if (( vl_rc != 0 )); then tail -n 30 "${vl_log}" | sed 's/^/  verilator| /' >&2; fi

RV32_BENCH="${bench}" RV32_CPP_RC="${cpp_rc}" RV32_VL_RC="${vl_rc}" \
RV32_CPP_LOG="${cpp_log}" RV32_VL_LOG="${vl_log}" python3 - <<'PY'
import json
import os
import re
import sys

PATTERN = re.compile(
    r"RESULT backend=\S+ cycles=(\d+) commits=(\d+) seconds=([0-9.]+) "
    r"cycles_per_second=([0-9.]+)"
)


def parse(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as stream:
            text = stream.read()
    except OSError:
        return None
    match = PATTERN.search(text)
    if not match:
        return None
    return {
        "cycles": int(match.group(1)),
        "commits": int(match.group(2)),
        "seconds": float(match.group(3)),
        "cycles_per_s": float(match.group(4)),
    }


bench = os.environ["RV32_BENCH"]
cpp_rc = int(os.environ["RV32_CPP_RC"])
vl_rc = int(os.environ["RV32_VL_RC"])
cpp = parse(os.environ["RV32_CPP_LOG"])
verilator = parse(os.environ["RV32_VL_LOG"])

reasons = []
if cpp_rc != 0 or cpp is None:
    reasons.append(f"cpp rc={cpp_rc}" + ("" if cpp else " no RESULT"))
if vl_rc != 0 or verilator is None:
    reasons.append(f"verilator rc={vl_rc}" + ("" if verilator else " no RESULT"))
if cpp and verilator and cpp["cycles"] != verilator["cycles"]:
    reasons.append(
        f"cycle mismatch cpp={cpp['cycles']} verilator={verilator['cycles']}"
    )

ok = not reasons
status = "pass" if ok else "fail"
verdict = "ok" if ok else "; ".join(reasons)


def emit(backend, data):
    print("AUTO_PERF_RESULT " + json.dumps({
        "case": bench,
        "backend": backend,
        "status": status,
        "cycles": data["cycles"] if data else None,
        "seconds": data["seconds"] if data else None,
        "cycles_per_s": data["cycles_per_s"] if data else None,
        "verdict": verdict,
    }, separators=(",", ":")))


emit("cpp", cpp)
emit("verilator", verilator)
sys.exit(0 if ok else 1)
PY
exit $?

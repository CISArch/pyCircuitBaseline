#!/usr/bin/env bash
# Dual-backend soc_vn RV64 bench case: build one benchmark image for the
# 64 KiB soc_vn RAM layout, run the shared soc_vn model on both backends
# (cpp driver + verilator tb), emit two AUTO_PERF_RESULT lines.
#
# The bench protocol uses fixed halt addresses as the verdict:
#   0x80007F00 = pass, 0x80007E00 = fail (see programs/bench/link.ld).
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rocketbench] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: run_rocket_bench_case.sh --bench <coremark|mm|multiply|qsort|median>
         [--max-cycles N]
EOF
}

bench=""
max_cycles=""
need_value() {
  [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) need_value "$@"; bench="$2"; shift 2;;
    --max-cycles) need_value "$@"; max_cycles="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done
[[ -n "${bench}" ]] || { usage; pyc_die "--bench is required"; }
max_cycles="${max_cycles:-${PYC_OPT_RUN_MAX_CYCLES:-100000000}}"
iterations="${PYC_OPT_BENCH_ITERATIONS:-10}"

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
baseline_dir="${repo_root}/designs/rocket_hand"
bench_root="${repo_root}/designs/rv32_benchmarks"
bench_prog="${baseline_dir}/programs/bench"
gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
objcopy="$(echo "${gcc}" | sed 's/gcc/objcopy/')"
out="$(pyc_out_root)/baselines/soc_vn_case"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
cxx_opt="${PYC_OPT_CXX_OPT:--O3}"
verilator_opt="${PYC_OPT_VERILATOR_OPT:--O3}"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
extra_pycc_args="${PYC_OPT_EXTRA_PYCC_ARGS:-}"
mkdir -p "${out}/bench" "${out}/model/device/verilog" "${out}/verilator" "${out}/logs"

log_dir="${out}/logs"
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

emit_fail() {
  BENCH_CASE="${bench}" BENCH_VERDICT="$1" python3 - <<'PY'
import json
import os
for backend in ("cpp", "verilator"):
    print("AUTO_PERF_RESULT " + json.dumps({
        "case": os.environ.get("BENCH_CASE", ""),
        "backend": backend,
        "status": "fail",
        "cycles": None,
        "seconds": None,
        "cycles_per_s": None,
        "verdict": os.environ.get("BENCH_VERDICT", ""),
    }, separators=(",", ":")))
PY
  exit 1
}

img="${out}/bench/${bench}.img"
elf="${out}/bench/${bench}.elf"

build_image() {
  local arch=(-march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany)
  local flags=(-O2 -ffreestanding -fno-builtin -nostdlib -nostartfiles
               -fno-strict-aliasing -DNDEBUG
               -I "${bench_root}/common")
  local srcs=()
  case "${bench}" in
    coremark)
      srcs=(-DITERATIONS="${iterations}" -I "${bench_root}/coremark"
            "${bench_root}/coremark/core_main.c"
            "${bench_root}/coremark/core_list_join.c"
            "${bench_root}/coremark/core_matrix.c"
            "${bench_root}/coremark/core_state.c"
            "${bench_root}/coremark/core_util.c"
            "${bench_root}/coremark/core_portme.c") ;;
    mm)
      srcs=(-DMM_N="${PYC_OPT_MM_N:-24}" -I "${bench_root}/common"
            "${bench_root}/riscv_tests/mm/mm_main.c") ;;
    multiply)
      mkdir -p "${out}/bench/src/multiply"
      cp "${bench_root}/riscv_tests/multiply/multiply_main.c" "${out}/bench/src/multiply/"
      srcs=(-I "${bench_prog}/dataset/multiply" -I "${bench_root}/common"
            -I "${bench_root}/riscv_tests/multiply"
            "${out}/bench/src/multiply/multiply_main.c"
            "${bench_root}/riscv_tests/multiply/multiply.c") ;;
    qsort)
      mkdir -p "${out}/bench/src/qsort"
      cp "${bench_root}/riscv_tests/qsort/qsort_main.c" "${out}/bench/src/qsort/"
      srcs=(-I "${bench_prog}/dataset/qsort" -I "${bench_root}/common"
            -I "${bench_root}/riscv_tests/qsort"
            "${out}/bench/src/qsort/qsort_main.c") ;;
    median)
      mkdir -p "${out}/bench/src/median"
      cp "${bench_root}/riscv_tests/median/median_main.c" "${out}/bench/src/median/"
      srcs=(-I "${bench_prog}/dataset/median" -I "${bench_root}/common"
            -I "${bench_root}/riscv_tests/median"
            "${out}/bench/src/median/median_main.c"
            "${bench_root}/riscv_tests/median/median.c") ;;
    *)
      usage; pyc_die "unknown bench: ${bench}" ;;
  esac
  "${gcc}" "${arch[@]}" "${flags[@]}" "${srcs[@]}" \
    -T "${bench_prog}/link.ld" "${bench_prog}/start.S" \
    "${bench_root}/common/runtime.c" -o "${elf}" || pyc_die "${bench} image build failed"
  "${objcopy}" -O binary "${elf}" "${img}" || pyc_die "${bench} objcopy failed"
  say "image: ${img} ($(du -h "${img}" | cut -f1))"
}

build_image || emit_fail "${bench} image build failed"

# Shared soc_vn model cache (same design as the dhrystone case).
cpp_rc=0
if [[ ! -f "${out}/model/project_manifest.json" ]]; then
  rm -rf "${out}/model"
  PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pycircuit.cli build "${baseline_dir}/tb/test_soc_vn.py" \
    --out-dir "${out}/model" --target cpp --jobs "${jobs}" --logic-depth "${logic_depth}" || true
fi
model_cpp="$(find "${out}/model/device/cpp" -name 'SocVn*.cpp' 2>/dev/null | head -1)"
if [[ -z "${model_cpp}" ]]; then
  pyc_warn "generated C++ model not found under ${out}/model/device/cpp"
  cpp_rc=1
else
  tc_include=""
  rt_lib=""
  for cand in "${tc_root}/include" "${tc_root}/install/include" "${tc_root}/toolchain/install/include" "${PYC_COMPILER_ROOT:-}/install/include" "${PYC_COMPILER_ROOT:-}/include" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/include" "${PYC_COMPILER_ROOT:-}/runtime/cpp"; do
    if [[ -f "${cand}/cpp/pyc_sim.hpp" ]]; then tc_include="${cand}"; break; fi
  done
  for cand in "${tc_root}/lib" "${tc_root}/lib64" "${tc_root}/install/lib" "${tc_root}/install/lib64" "${tc_root}/toolchain/install/lib" "${tc_root}/toolchain/install/lib64" "${PYC_COMPILER_ROOT:-}/install/lib" "${PYC_COMPILER_ROOT:-}/install/lib64" "${PYC_COMPILER_ROOT:-}/build/lib" "${PYC_COMPILER_ROOT:-}/build/lib64" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/lib" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/lib64"; do
    if [[ -f "${cand}/libpyc4_runtime.a" ]]; then rt_lib="${cand}/libpyc4_runtime.a"; break; fi
  done
  if [[ -z "${tc_include}" || -z "${rt_lib}" ]]; then
    pyc_warn "pycircuit runtime headers or libpyc4_runtime.a not found"
    cpp_rc=1
  else
    driver="${out}/driver_bench_cpp"
    if [[ ! -x "${driver}" || "${model_cpp}" -nt "${driver}" ]]; then
      g++ -std=c++17 ${cxx_opt} -I "${tc_include}" -I "$(dirname "${model_cpp}")" \
        "${baseline_dir}/tools/driver_vn_bench_timed.cpp" "${model_cpp}" \
        "${rt_lib}" -lpthread \
        -o "${driver}" || cpp_rc=1
    fi
    if [[ "${cpp_rc}" -eq 0 ]]; then
      "${driver}" "${img}" "${max_cycles}" "${bench}" || cpp_rc=$?
    fi
  fi
fi

vl_rc=0
design_pyc="${out}/model/device/design.pyc"
vl_top="${out}/model/device/verilog/TestSocVn.v"
vl_exe="${out}/verilator/soc_vn_bench_verilator"
if [[ ! -f "${design_pyc}" ]]; then
  pyc_warn "frontend emit failed (${design_pyc} missing)"
  vl_rc=1
else
  if [[ ! -f "${vl_top}" || "${design_pyc}" -nt "${vl_top}" ]]; then
    "${PYCC}" "${design_pyc}" --emit=verilog --flatten \
      -o "${vl_top}" --logic-depth="${logic_depth}" ${extra_pycc_args} || vl_rc=1
  fi
fi
if [[ "${vl_rc}" -eq 0 ]]; then
  verilator_bin="${VERILATOR:-verilator}"
  if [[ ! -x "${vl_exe}" || "${vl_top}" -nt "${vl_exe}" ]]; then
    "${verilator_bin}" --cc --exe --build --top-module TestSocVn \
      -Wno-fatal ${verilator_opt} -j "${jobs}" --Mdir "${out}/verilator" \
      -I"${tc_root}/include/verilog" \
      "${vl_top}" "${baseline_dir}/tools/tb_verilator_bench.cpp" \
      -CFLAGS "-std=c++17 ${cxx_opt}" -o soc_vn_bench_verilator || vl_rc=1
  fi
fi
if [[ "${vl_rc}" -eq 0 ]]; then
  "${vl_exe}" "${img}" "${max_cycles}" "${bench}" || vl_rc=$?
fi

if [[ "${cpp_rc}" -ne 0 || "${vl_rc}" -ne 0 ]]; then
  pyc_warn "soc_vn bench case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc})"
  exit 1
fi
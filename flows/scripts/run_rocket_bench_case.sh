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
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
mkdir -p "${out}/bench" "${out}/logs"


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

# Generated model from third_party/fir2pyc (designs/rocket), via lib.sh dispatch.
cpp_rc=0
model_dir="$(pyc_build_model "${repo_root}/designs/rocket" "${out}/model" "${jobs}" "${logic_depth}")" || cpp_rc=1
if [[ "${cpp_rc}" -eq 0 ]]; then
  driver="${out}/driver_bench_cpp"
  "${repo_root}/flows/scripts/build_rocket_driver.sh" "${model_dir}" "${driver}" || cpp_rc=1
fi
if [[ "${cpp_rc}" -eq 0 ]]; then
  "${driver}" "${img}" "${max_cycles}" "${bench}" || cpp_rc=$?
fi


# Verilator backend: the generated bench model exposes only clock/reset/
# pyc_clk/pyc_rst/iosuccess, and iosuccess is a constant with SimDTM stubbed,
# so the flat Verilog has no halt/PC or exit observation port yet.
vl_rc=0
vl_top="${out}/model/rocket/bench/model/device/verilog/TestHarness.v"
if [[ ! -f "${vl_top}" ]]; then
  pyc_warn "generated Verilog not found (${vl_top})"
  vl_rc=1
fi
pyc_warn "Verilator backend unavailable: the generated bench model has no halt/PC port"
vl_rc=1


if [[ "${cpp_rc}" -ne 0 || "${vl_rc}" -ne 0 ]]; then
  pyc_warn "soc_vn bench case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc})"
  exit 1
fi
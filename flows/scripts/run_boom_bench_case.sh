#!/usr/bin/env bash
# RV64 bench case on the imported BOOM (BoomTrimHarness). The image is the
# workload/benchmarks image of the Rocket bench cases, adapted for the BOOM
# drivers by designs/boom/tools/bench_image.py; the drivers end the run at the
# fetch of the bench halt address. Every backend gets its own wall-clock budget.
#
# Usage: run_boom_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median>
#          [--max-cycles N] [--with-golden]
#        --with-golden adds the firtool/Verilator reference backend.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[boombench] $*" >&2; }

bench=""
max_cycles=""
with_golden=0
need_value() {
  [[ $# -ge 2 ]] || { echo "usage: run_boom_bench_case.sh --bench <name> [--max-cycles N] [--with-golden]" >&2; pyc_die "missing value for $1"; }
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) need_value "$@"; bench="$2"; shift 2;;
    --max-cycles) need_value "$@"; max_cycles="$2"; shift 2;;
    --with-golden) with_golden=1; shift;;
    -h|--help) echo "usage: run_boom_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median> [--max-cycles N] [--with-golden]"; exit 0;;
    *) echo "usage: run_boom_bench_case.sh --bench <name> [--max-cycles N] [--with-golden]" >&2; pyc_die "unknown argument: $1";
  esac
done
[[ -n "${bench}" ]] || pyc_die "--bench is required"

pyc_find_pycc
[[ -n "${FIRTOOL:-}" && -x "${FIRTOOL}" ]] || pyc_die "missing FIRTOOL (CIRCT firtool 1.62.0)"
max_cycles="${max_cycles:-${PYC_OPT_RUN_MAX_CYCLES:-100000000}}"
outer_timeout="${PYC_CASE_OUTER_TIMEOUT_S:-90}"
budget_ms="${PYC_CASE_BUDGET_MS:-60000}"
warmup_ms="${PYC_CASE_WARMUP_MS:-5000}"
out="$(pyc_out_root)/baselines/boom_bench_case"
boom_out="$(pyc_out_root)/boom"
mkdir -p "${out}/bench" "${out}/logs"

emit_fail() {
  local verdict="$1"
  pyc_emit_result "${bench}" cpp fail "" "" "" "${verdict}" false 0
  pyc_emit_result "${bench}" verilator fail "" "" "" "${verdict}" false 0
  [[ "${with_golden}" -eq 1 ]] && pyc_emit_result "${bench}" golden fail "" "" "" "${verdict}" false 0
  exit 1
}

# The same image the Rocket bench cases run, with the verdict stubs for the BOOM drivers.
img_dir="${out}/bench"
img="${img_dir}/${bench}.img"
hex="${img_dir}/${bench}.boom.hex"
pyc_build_bench_image "${bench}" "${img_dir}" || emit_fail "image_build_failed"
python3 "${PYC_ROOT_DIR}/designs/boom/tools/bench_image.py" "${img}" "${hex}" || emit_fail "image_convert_failed"

say "building BOOM models"
[[ -x "${boom_out}/soc_run" ]] || "${PYC_ROOT_DIR}/flows/scripts/build_boom.sh" || emit_fail "model_build_failed"
[[ -x "${boom_out}/dut_verilog/dut_verilog_run" ]] || "${PYC_ROOT_DIR}/flows/scripts/build_boom_verilog.sh" || emit_fail "model_build_failed"
if [[ "${with_golden}" -eq 1 && ! -x "${boom_out}/gold/gold_run" ]]; then
  "${PYC_ROOT_DIR}/flows/scripts/build_boom_gold.sh" || emit_fail "model_build_failed"
fi

# The testbenches hold the image path in a 128-byte register: run next to the image
# and pass its bare name.
cd "${img_dir}"
run_args=("+memhex=${bench}.boom.hex" "+maxcycles=${max_cycles}" "+sig_words=1" "+case=${bench}")
say "running ${bench} C++ (budget=${budget_ms}ms, outer=${outer_timeout}s)"
pyc_run_case_backend "${bench}" cpp "${out}/logs/${bench}.cpp.log" "${outer_timeout}" \
  "${budget_ms}" "${warmup_ms}" "${boom_out}/soc_run" "${run_args[@]}"
cpp_rc=$?

say "running ${bench} Verilator (budget=${budget_ms}ms, outer=${outer_timeout}s)"
pyc_run_case_backend "${bench}" verilator "${out}/logs/${bench}.verilator.log" "${outer_timeout}" \
  "${budget_ms}" "${warmup_ms}" "${boom_out}/dut_verilog/dut_verilog_run" "${run_args[@]}"
vl_rc=$?

golden_rc=0
if [[ "${with_golden}" -eq 1 ]]; then
  say "running ${bench} golden (budget=${budget_ms}ms, outer=${outer_timeout}s)"
  pyc_run_case_backend "${bench}" golden "${out}/logs/${bench}.golden.log" "${outer_timeout}" \
    "${budget_ms}" "${warmup_ms}" "${boom_out}/gold/gold_run" "${run_args[@]}"
  golden_rc=$?
fi

if [[ "${cpp_rc}" -eq 1 || "${vl_rc}" -eq 1 || "${golden_rc}" -eq 1 ]]; then
  pyc_warn "${bench} case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc}, golden rc=${golden_rc})"
  exit 1
fi
exit 0

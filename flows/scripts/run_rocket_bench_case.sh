#!/usr/bin/env bash
# RV64 bench case on the fir2pyc-generated Rocket TestHarness (bench variant).
# The image is poked into the AXI4RAM lanes, halt addresses hold a stub that
# writes a sentinel into uncached MMIO, and every backend reads the same word at
# the same posedge. --with-chisel adds the firtool/Verilator reference backend.
#
# Each backend gets its own wall-clock budget; only the simulator process is
# timed, never image/model generation or compilation.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rocketbench] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: run_rocket_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median>
         [--max-cycles N] [--with-chisel]
EOF
}

bench=""
max_cycles=""
with_chisel=0
need_value() {
  [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) need_value "$@"; bench="$2"; shift 2;;
    --max-cycles) need_value "$@"; max_cycles="$2"; shift 2;;
    --with-chisel) with_chisel=1; shift;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done
[[ -n "${bench}" ]] || { usage; pyc_die "--bench is required"; }

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
bench_root="${repo_root}/workload/benchmarks"
max_cycles="${max_cycles:-${PYC_OPT_RUN_MAX_CYCLES:-100000000}}"
outer_timeout="${PYC_CASE_OUTER_TIMEOUT_S:-90}"
budget_ms="${PYC_CASE_BUDGET_MS:-60000}"
warmup_ms="${PYC_CASE_WARMUP_MS:-5000}"

# Another design on this flow (the BOOM tile) keeps its outputs apart through
# BENCH_CASE_DIR and ROCKET_OUT.
out="$(pyc_out_root)/baselines/${BENCH_CASE_DIR:-rocket_bench_case}"
rocket_out="${ROCKET_OUT:-$(pyc_out_root)/rocket}"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
verilator_opt="${PYC_OPT_VERILATOR_OPT:--O3}"
jobs="${PYC_OPT_BUILD_JOBS:-$(nproc)}"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
mkdir -p "${out}/bench" "${out}/logs" "${out}/verilator"

emit_fail() {
  local verdict="$1"
  pyc_emit_result "${bench}" cpp fail "" "" "" "${verdict}" false 0
  pyc_emit_result "${bench}" verilator fail "" "" "" "${verdict}" false 0
  if [[ "${with_chisel}" -eq 1 ]]; then
    pyc_emit_result "${bench}" verilator_chisel fail "" "" "" "${verdict}" false 0
  fi
  exit 1
}

# The Verilator tb preloads/reads the RAM lanes by XMR name. Mark only the
# memory arrays public_flat_rw (16 instances share two declarations); a global
# --public-flat-rw makes the whole model ~150x slower.
patch_verilator_mems() {
  local file="$1"
  python3 - "${file}" <<'PY'
import sys

path = sys.argv[1]
text = open(path).read()
replacements = (
    ("reg [DATA_WIDTH-1:0] mem [0:DEPTH-1];",
     "reg [DATA_WIDTH-1:0] mem [0:DEPTH-1] /*verilator public_flat_rw*/;"),
    ("reg [7:0] mem [0:DEPTH-1];",
     "reg [7:0] mem [0:DEPTH-1] /*verilator public_flat_rw*/;"),
)
changed = False
for old, new in replacements:
    if old in text:
        text = text.replace(old, new)
        changed = True
if not changed and "/*verilator public_flat_rw*/" not in text:
    sys.exit("no memory array declaration in " + path)
open(path, "w").write(text)
PY
}

# Canonical benchmark image from workload/benchmarks; the same image is
# consumed by both backends. median is compiled here so MEDIAN_REPEAT is a
# parameter instead of a source edit.
img_dir="${out}/bench"
img="${img_dir}/${bench}.img"
pyc_build_bench_image "${bench}" "${img_dir}" || emit_fail "${bench} image build failed"

# Generated bench-variant model from designs/rocket (fir2pyc pipeline).
say "building bench model (variant=bench)"
"${repo_root}/flows/scripts/build_rocket.sh" --variant bench --out-dir "${rocket_out}" \
  || emit_fail "bench model build failed"
patch_verilator_mems "${rocket_out}/bench/model/device/verilog/pyc_primitives.v" \
  || emit_fail "verilator memory visibility patch failed"
model_dir="${rocket_out}/bench/model/device/cpp"
driver="${out}/bench/driver_bench_cpp"
"${repo_root}/flows/scripts/build_rocket_driver.sh" "${model_dir}" "${driver}" bench \
  || emit_fail "bench driver build failed"

# Verilator backend: the memory arrays are public_flat_rw, so the XMR names
# preload/read them without making the whole model public.
vl_dir="${rocket_out}/bench/model/device/verilog"
vl_mdir="${out}/verilator"
if [[ "${with_chisel}" -eq 1 ]]; then
  vl_mdir="${out}/verilator_compare"
fi
vl_exe="${vl_mdir}/rocket_bench_vl"
need_build=0
[[ -x "${vl_exe}" ]] || need_build=1
[[ "${vl_dir}/TestHarness.v" -nt "${vl_exe}" ]] && need_build=1
for src in "${repo_root}/designs/rocket/tools/tb_rocket_bench.cpp" \
           "${repo_root}/designs/rocket/tools/case_budget.hpp"; do
  [[ "${src}" -nt "${vl_exe}" ]] && need_build=1
done
if [[ ! -f "${vl_dir}/TestHarness.v" ]]; then
  emit_fail "generated Verilog not found (${vl_dir}/TestHarness.v)"
fi
if [[ "${need_build}" -eq 1 ]]; then
  if [[ "${with_chisel}" -eq 1 ]]; then
    say "building Verilator bench model (explicit -O3)"
    mapfile -t vl_sources < <(find "${vl_dir}" -maxdepth 1 -name '*.v' | sort)
    pyc_verilator_build "${vl_mdir}" TestHarness rocket_bench_vl \
      "-O3 -DNDEBUG -std=c++17 -I${repo_root}/designs/rocket/tools" "${jobs}" \
      -I"${tc_root}/include/verilog" "${vl_sources[@]}" \
      "${repo_root}/designs/rocket/tools/tb_rocket_bench.cpp" \
      || { tail -n 30 "${vl_mdir}/verilator-build.log" >&2; emit_fail "Verilator bench build failed"; }
  else
    say "building Verilator bench model"
    ( cd "${vl_dir}" && "${VERILATOR:-verilator}" --cc --exe --build \
        -Wno-fatal ${verilator_opt} -j "${jobs}" --Mdir "${vl_mdir}" --top-module TestHarness \
        -I"${tc_root}/include/verilog" *.v \
        "${repo_root}/designs/rocket/tools/tb_rocket_bench.cpp" \
        -CFLAGS "-O3 -DNDEBUG -std=c++17 -I${repo_root}/designs/rocket/tools" \
        -o rocket_bench_vl ) || emit_fail "Verilator bench build failed"
  fi
fi

chisel_exe=""
chisel_rc=0
if [[ "${with_chisel}" -eq 1 ]]; then
  say "building Chisel/firtool Verilator bench model"
  if "${repo_root}/flows/scripts/build_rocket_chisel.sh" \
      --out-dir "${rocket_out}" \
      --bench-fir "${rocket_out}/bench/TestHarness.bench.fir"; then
    chisel_exe="${rocket_out}/chisel/obj/rocket_bench_chisel_vl"
  else
    pyc_emit_result "${bench}" verilator_chisel fail "" "" "" "chisel_model_build_failed" false 0
    chisel_rc=1
  fi
fi

say "running ${bench} C++ (budget=${budget_ms}ms, outer=${outer_timeout}s)"
pyc_run_case_backend "${bench}" cpp "${out}/logs/${bench}.cpp.log" "${outer_timeout}" \
  "${budget_ms}" "${warmup_ms}" "${driver}" "${img}" "${max_cycles}" "${bench}"
cpp_rc=$?

say "running ${bench} Verilator (budget=${budget_ms}ms, outer=${outer_timeout}s)"
pyc_run_case_backend "${bench}" verilator "${out}/logs/${bench}.verilator.log" \
  "${outer_timeout}" "${budget_ms}" "${warmup_ms}" "${vl_exe}" \
  "${img}" "${max_cycles}" "${bench}"
vl_rc=$?

if [[ "${with_chisel}" -eq 1 && -n "${chisel_exe}" ]]; then
  say "running ${bench} Chisel Verilator (budget=${budget_ms}ms, outer=${outer_timeout}s)"
  pyc_run_case_backend "${bench}" verilator_chisel "${out}/logs/${bench}.verilator_chisel.log" \
    "${outer_timeout}" "${budget_ms}" "${warmup_ms}" "${chisel_exe}" \
    "${img}" "${max_cycles}" "${bench}"
  chisel_rc=$?
fi

if [[ "${cpp_rc}" -eq 1 || "${vl_rc}" -eq 1 || "${chisel_rc}" -eq 1 ]]; then
  pyc_warn "${bench} case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc}, chisel rc=${chisel_rc})"
  exit 1
fi
exit 0

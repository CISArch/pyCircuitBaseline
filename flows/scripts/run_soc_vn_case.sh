#!/usr/bin/env bash
# Dual-backend Dhrystone case on the fir2pyc-generated Rocket TestHarness.
# The dtm variant keeps SimDTM as a pyc.ext_module: fesvr loads the ELF over
# DMI and the HTIF exit is the verdict for both the C++ driver and Verilator.
# Each backend gets its own wall-clock budget; the budget is measured only
# around the simulator process, never around model generation or compilation.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[dhrystone] $*" >&2; }

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
bench_root="${repo_root}/third_party/benchmarks"
gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
case_id="dhrystone"
dhry_runs="${PYC_OPT_RUN_DHRY_RUNS:-${DHRY_RUNS:-1000}}"
max_cycles="${PYC_OPT_RUN_MAX_CYCLES:-100000000}"
outer_timeout="${PYC_CASE_OUTER_TIMEOUT_S:-90}"
budget_ms="${PYC_CASE_BUDGET_MS:-60000}"
warmup_ms="${PYC_CASE_WARMUP_MS:-5000}"

out="$(pyc_out_root)/baselines/soc_vn_case"
rocket_out="$(pyc_out_root)/rocket"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
verilator_opt="${PYC_OPT_VERILATOR_OPT:--O3}"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
mkdir -p "${out}/dhry" "${out}/logs" "${out}/verilator_dtm"

emit_fail() {
  local verdict="$1"
  pyc_emit_result "${case_id}" cpp fail "" "" "" "${verdict}" false 0
  pyc_emit_result "${case_id}" verilator fail "" "" "" "${verdict}" false 0
  exit 1
}

# Rebuild the benchmark program with the DTM/HTIF boot shim: the program
# reports into 0x80007F00 and ebreaks, the shim writes tohost, fesvr stops.
dhry_src="${bench_root}/rocket64/dhrystone"
objcopy="$(echo "${gcc}" | sed 's/gcc$/objcopy/')"
elf="${out}/dhry/dhrystone64_${dhry_runs}.elf"
img="${out}/dhry/dhrystone64_${dhry_runs}.img"
mkdir -p "${out}/dhry"
say "building dhrystone image (DHRY_RUNS=${dhry_runs})"
"${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
  -c "${repo_root}/designs/rocket/tools/dhrystone_dtm_start.S" -o "${out}/dhry/start.o" \
  || emit_fail "dhrystone start build failed"
"${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
  -c "${dhry_src}/runtime.c" -o "${out}/dhry/runtime.o" \
  || emit_fail "dhrystone runtime build failed"
"${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 -DDHRY_RUNS="${dhry_runs}" \
  -c "${dhry_src}/dhry_port.c" -o "${out}/dhry/dhry_port.o" \
  || emit_fail "dhrystone port build failed"
"${gcc}" -nostdlib -nostartfiles -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
  -T "${dhry_src}/link.ld" -Wl,--defsym=tohost=0x8000F000 -Wl,--defsym=fromhost=0x8000F040 \
  "${out}/dhry/start.o" "${out}/dhry/runtime.o" "${out}/dhry/dhry_port.o" \
  -o "${elf}" || emit_fail "dhrystone image link failed"
"${objcopy}" -O binary "${elf}" "${img}" || emit_fail "dhrystone objcopy failed"
nm_tool="$(echo "${gcc}" | sed 's/gcc$/nm/')"
if [[ -x "${nm_tool}" ]] && ! "${nm_tool}" "${elf}" | grep -q ' tohost$'; then
  emit_fail "dhrystone ELF lacks tohost/fromhost HTIF symbols"
fi

# dtm variant: generated C++ model + driver, then generated Verilog + Verilator.
say "building dtm model (variant=dtm)"
"${repo_root}/flows/scripts/build_rocket.sh" --variant dtm --out-dir "${rocket_out}" \
  || emit_fail "dtm model build failed"
model_dir="${rocket_out}/dtm/model/device/cpp"
driver="${out}/dhry/driver_dtm"
"${repo_root}/flows/scripts/build_rocket_driver.sh" "${model_dir}" "${driver}" dtm \
  || emit_fail "dtm driver build failed"

vl_dir="${rocket_out}/dtm/model/device/verilog"
vl_mdir="${out}/verilator_dtm"
vl_exe="${vl_mdir}/rocket_dtm_vl"
need_build=0
[[ -x "${vl_exe}" ]] || need_build=1
[[ "${vl_dir}/TestHarness.v" -nt "${vl_exe}" ]] && need_build=1
for src in "${repo_root}/designs/rocket/tools/SimDTM.v" \
           "${repo_root}/designs/rocket/tools/simdtm_vl.cpp" \
           "${repo_root}/designs/rocket/tools/tb_rocket_dtm.cpp" \
           "${repo_root}/designs/rocket/tools/case_budget.hpp"; do
  [[ "${src}" -nt "${vl_exe}" ]] && need_build=1
done
if [[ "${need_build}" -eq 1 ]]; then
  : "${PYC_FESVR_INC:?set PYC_FESVR_INC to the dir containing fesvr/dtm.h}"
  : "${PYC_FESVR_LIBDIR:?set PYC_FESVR_LIBDIR to the dir containing libfesvr.a}"
  say "building Verilator dtm model"
  ( cd "${vl_dir}" && "${VERILATOR:-verilator}" --cc --exe --build --top-module TestHarness \
      -Wno-fatal ${verilator_opt} -j "${jobs}" --Mdir "${vl_mdir}" \
      -I"${tc_root}/include/verilog" *.v \
      "${repo_root}/designs/rocket/tools/SimDTM.v" \
      "${repo_root}/designs/rocket/tools/tb_rocket_dtm.cpp" \
      "${repo_root}/designs/rocket/tools/simdtm_vl.cpp" \
      -CFLAGS "-O3 -DNDEBUG -std=c++17 -I${repo_root}/designs/rocket/tools -I${PYC_FESVR_INC}" \
      -LDFLAGS "-L${PYC_FESVR_LIBDIR} -lfesvr -lpthread -ldl" \
      -o rocket_dtm_vl ) || emit_fail "Verilator dtm build failed"
fi

# One backend per invocation. The outer timeout is only a safety net for a
# hung simulator; the driver/tb exits cleanly at its own budget.
run_backend() {
  local backend="$1" log="$2"
  shift 2
  local start_ms end_ms rc elapsed status
  start_ms="$(date +%s%3N)"
  PYC_CASE_BUDGET_MS="${budget_ms}" PYC_CASE_WARMUP_MS="${warmup_ms}" \
    timeout --signal=TERM --kill-after=5s "${outer_timeout}s" "$@" >"${log}" 2>&1
  rc=$?
  end_ms="$(date +%s%3N)"
  cat "${log}"
  if [[ "${rc}" -eq 124 || "${rc}" -eq 137 ]]; then
    elapsed=$(( (end_ms - start_ms) / 1000 ))
    pyc_emit_result "${case_id}" "${backend}" timeout "" "${elapsed}" "" \
      "outer_timeout_${outer_timeout}s" false 0
    return 2
  fi
  if ! grep -q 'AUTO_PERF_RESULT' "${log}"; then
    pyc_emit_result "${case_id}" "${backend}" fail "" "" "" "driver_exit_${rc}" false 0
    return 1
  fi
  status="$(sed -n 's/.*"status":"\([^"]*\)".*/\1/p' "${log}" | tail -n 1)"
  [[ "${status}" == "fail" ]] && return 1
  return 0
}

say "running dhrystone C++ (budget=${budget_ms}ms, outer=${outer_timeout}s)"
run_backend cpp "${out}/logs/dhrystone.cpp.log" "${driver}" "${max_cycles}" "${elf}" "${case_id}"
cpp_rc=$?

say "running dhrystone Verilator (budget=${budget_ms}ms, outer=${outer_timeout}s)"
run_backend verilator "${out}/logs/dhrystone.verilator.log" "${vl_exe}" \
  "${elf}" "${max_cycles}" "${case_id}"
vl_rc=$?

if [[ "${cpp_rc}" -eq 1 || "${vl_rc}" -eq 1 ]]; then
  pyc_warn "dhrystone case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc})"
  exit 1
fi
exit 0

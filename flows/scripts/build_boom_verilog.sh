#!/usr/bin/env bash
# Build the pycc-Verilog cross-check model of the imported BOOM (BoomTrimHarness):
#
#   BoomTrimHarness.mlir (from build_boom.sh)
#     --pycc --emit=verilog---->  BoomTrimHarness.v
#     --gen_dut_verilog_tb.py-->  SocTop.sv wrapper + filelist
#     --Verilator--------------->  dut_verilog_run (driver: designs/boom/tools/dut_verilog_run.cpp)
#
# Usage: build_boom_verilog.sh [--out-dir DIR]
# Env: PYC_OPT_LOGIC_DEPTH   pycc --logic-depth (default 1024)
#      PYC_OPT_BUILD_JOBS    Verilator parallel jobs (default: nproc)
#      PYC_VERILOG_RUNTIME   pyCircuit runtime/verilog primitives
#                           (default: $PYC_COMPILER_ROOT/runtime/verilog)
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[boom-verilog] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: build_boom_verilog.sh [--out-dir DIR]
  --out-dir  output root holding BoomTrimHarness.mlir (default: .pycircuit_out/boom)
EOF
}

out=""
need_value() { [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir) need_value "$@"; out="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done

pyc_find_pycc
out="${out:-$(pyc_out_root)/boom}"
mlir="${out}/BoomTrimHarness.mlir"
[[ -s "${mlir}" ]] || pyc_die "missing ${mlir} (run build_boom.sh first)"
tools_dir="${PYC_ROOT_DIR}/designs/boom/tools"
driver="${tools_dir}/dut_verilog_run.cpp"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-1024}"
jobs="${PYC_OPT_BUILD_JOBS:-$(nproc)}"
pycv="${PYC_VERILOG_RUNTIME:-${PYC_COMPILER_ROOT:-}/runtime/verilog}"
[[ -f "${pycv}/pyc_sync_mem_nm.v" ]] || pyc_die "pycircuit verilog primitives not found (set PYC_COMPILER_ROOT or PYC_VERILOG_RUNTIME)"
verilator="${VERILATOR:-verilator}"
command -v "${verilator}" >/dev/null 2>&1 || pyc_die "missing verilator"
vroot="$(cd -- "$(dirname -- "$(command -v "${verilator}")")/../share/verilator" && pwd)"

w="${out}/dut_verilog"
rm -rf "${w}"
mkdir -p "${w}/tb" "${w}/obj"

say "pycc --emit=verilog"
"${PYCC}" "${mlir}" --emit=verilog --logic-depth="${logic_depth}" -o "${w}/BoomTrimHarness.v" \
  > "${w}/pycc_verilog.log" 2>&1 || { tail -n 20 "${w}/pycc_verilog.log" >&2; pyc_die "pycc verilog emit failed"; }

say "wrapper"
python3 "${tools_dir}/gen_dut_verilog_tb.py" "${w}" "${w}/tb" "${pycv}" || pyc_die "wrapper generation failed"

say "verilator"
"${verilator}" --cc -Wno-lint -Wno-fatal --x-initial 0 --top-module SocTop \
  -I"${w}/tb" -I"${pycv}" -j "${jobs}" --Mdir "${w}/obj" -f "${w}/tb/dut.f" --build-jobs "${jobs}" \
  > "${w}/verilator.log" 2>&1 || { grep -E '%Error' -A5 "${w}/verilator.log" | head -40 >&2; pyc_die "verilator failed"; }

say "make obj"
make -C "${w}/obj" -f VSocTop.mk -j "${jobs}" VM_PREFIX=VSocTop > "${w}/make_obj.log" 2>&1 \
  || { tail -n 30 "${w}/make_obj.log" >&2; pyc_die "verilator model build failed"; }

say "link"
"${CXX:-g++}" -O2 -std=c++17 -I"${w}/obj" -I"${vroot}/include" -I"${vroot}/include/vltstd" \
  "${driver}" "${w}/obj/VSocTop__ALL.a" "${w}/obj/libverilated.a" -lvpi -lpthread -latomic \
  -o "${w}/dut_verilog_run" || pyc_die "driver link failed"

cat <<EOF
BOOM_VERILOG ${w}/BoomTrimHarness.v
BOOM_VERILOG_BIN ${w}/dut_verilog_run
EOF
exit 0

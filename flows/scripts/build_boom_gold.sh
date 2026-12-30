#!/usr/bin/env bash
# Build the golden BOOM model: the stripped FIRRTL through firtool to SystemVerilog and
# Verilator. firtool rejects the printf / assert statements of the raw BoomTrimHarness.fir,
# so the input is the stripped file; no logic line differs from the raw design.
#
# Usage: build_boom_gold.sh [--out-dir DIR]
# Env: FIRTOOL            firtool 1.62.0
#      PYC_OPT_BUILD_JOBS Verilator parallel jobs (default: nproc)
#      VSRC              rocket-chip vsrc (default: designs/rocket/tools/chisel)
#      BOOM_FIR           prebuilt stripped FIRRTL (default: generated from the sources on first use)
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[boom-gold] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: build_boom_gold.sh [--out-dir DIR]
  --out-dir  output root (default: .pycircuit_out/boom)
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

firtool="${FIRTOOL:-}"
[[ -n "${firtool}" && -x "${firtool}" ]] || pyc_die "missing firtool (set FIRTOOL)"
verilator="${VERILATOR:-verilator}"
command -v "${verilator}" >/dev/null 2>&1 || pyc_die "missing verilator"
vroot="$(cd -- "$(dirname -- "$(command -v "${verilator}")")/../share/verilator" && pwd)"
tools_dir="${PYC_ROOT_DIR}/designs/boom/tools"
fir="$(pyc_boom_fir)"
vsrc="${VSRC:-${PYC_ROOT_DIR}/designs/rocket/tools/chisel}"
jobs="${PYC_OPT_BUILD_JOBS:-$(nproc)}"
out="${out:-$(pyc_out_root)/boom}"
work="${out}/gold"
mkdir -p "${work}/sv" "${work}/tb" "${work}/obj"

say "firtool"
if [[ ! -f "${work}/sv/BoomTrimHarness.sv" ]]; then
  "${firtool}" --format=fir --split-verilog -O=debug -o "${work}/sv" "${fir}" \
    || pyc_die "firtool failed"
fi

say "wrapper"
GOLD="${work}/sv" OUT="${work}/tb" VSRC="${vsrc}" python3 "${tools_dir}/gen_gold_tb.py" \
  || pyc_die "wrapper generation failed"

say "verilator"
"${verilator}" --cc -Wno-lint -Wno-fatal --x-initial 0 --top-module SocTop -I"${work}/tb" \
  -j "${jobs}" --Mdir "${work}/obj" -f "${work}/tb/gold.f" --build-jobs "${jobs}" \
  > "${work}/verilator.log" 2>&1 \
  || { grep -E '%Error' -A5 "${work}/verilator.log" | head -40 >&2; pyc_die "verilator failed"; }

say "make obj"
make -C "${work}/obj" -f VSocTop.mk -j "${jobs}" VM_PREFIX=VSocTop > "${work}/make_obj.log" 2>&1 \
  || { tail -n 30 "${work}/make_obj.log" >&2; pyc_die "verilator model build failed"; }

say "link"
"${CXX:-g++}" -O2 -std=c++17 -I"${work}/obj" -I"${vroot}/include" -I"${vroot}/include/vltstd" \
  "${tools_dir}/gold_run.cpp" "${work}/obj/VSocTop__ALL.a" "${work}/obj/libverilated.a" \
  -lvpi -lpthread -latomic -o "${work}/gold_run" || pyc_die "driver link failed"

cat <<EOF
BOOM_GOLD_BIN ${work}/gold_run
EOF
exit 0

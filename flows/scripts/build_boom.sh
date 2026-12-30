#!/usr/bin/env bash
# Build the pyCircuit C++ model of the imported BOOM (BoomTrimHarness):
#
#   designs/boom/riscv-boom + designs/boom/scala
#     --build_boom_fir.sh---->  BoomTrimHarness.stripped.fir
#     --flows/fir2pyc emit-->   BoomTrimHarness.mlir
#     --instance result-type pre-check
#     --pycc --emit=cpp------->  BoomTrimHarness_gen.cpp
#     --g++-------------------->  soc_run (driver: designs/boom/tools/soc_run.cpp)
#
# pycc needs --logic-depth=1024 for this design: the deepest combinational cone is 277
# levels, above the default limit of 32. The flag only lifts the guard (WNS 747 / TNS 0).
#
# The driver includes the generated model, so the two form one translation unit.
#
# Usage: build_boom.sh [--out-dir DIR] [skip-emit] [skip-check] [skip-pycc]
#   A skip word keeps the existing artifact of that stage.
# Env: FIRTOOL            firtool 1.62.0 binary used by fir2pyc
#      FIR2PYC_DIR        fir2pyc checkout (default: flows/fir2pyc); needs CISArch/fir2pyc PR #59
#      BOOM_FIR           prebuilt stripped FIRRTL (default: generated from the sources on first use)
#      PYC_OPT_LOGIC_DEPTH pycc --logic-depth (default 1024)
#      PYC_OPT_CXX_OPT     driver optimization flags (default -O1)
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[boom] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: build_boom.sh [--out-dir DIR] [skip-emit] [skip-check] [skip-pycc]
  --out-dir  output root (default: .pycircuit_out/boom)
  skip-emit / skip-check / skip-pycc   keep the existing artifact of that stage
env:
  FIRTOOL            firtool 1.62.0 used by fir2pyc
  FIR2PYC_DIR        fir2pyc checkout (default: flows/fir2pyc), needs fir2pyc PR #59
  BOOM_FIR           prebuilt stripped FIRRTL (default: generated from the sources on first use)
  PYC_OPT_LOGIC_DEPTH pycc --logic-depth (default 1024)
  PYC_OPT_CXX_OPT     driver optimization flags (default -O1)
EOF
}

out=""
skips=()
need_value() { [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir) need_value "$@"; out="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    skip-emit|skip-check|skip-pycc) skips+=("$1"); shift;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done
skip() { local w; for w in "${skips[@]+"${skips[@]}"}"; do [[ "$w" == "$1" ]] && return 0; done; return 1; }

pyc_find_pycc
[[ -n "${FIRTOOL:-}" && -x "${FIRTOOL}" ]] || pyc_die "missing FIRTOOL (CIRCT firtool 1.62.0)"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
tc_include="${tc_root}/include"
[[ -f "${tc_include}/cpp/pyc_sim.hpp" ]] || pyc_die "pycircuit runtime headers not found (set PYC_TOOLCHAIN_ROOT)"
f2p_dir="${FIR2PYC_DIR:-${PYC_ROOT_DIR}/flows/fir2pyc}"
[[ -f "${f2p_dir}/src/fir2pyc/cli.py" ]] || pyc_die "missing fir2pyc (git submodule update --init, or set FIR2PYC_DIR)"
# The image loaders assume fir2pyc names the byte lanes of a vector memory by vector index
# (mem_1 = data[7:0]); fir2pyc before CISArch/fir2pyc PR #59 numbered them in emission order
# and an image loaded this way comes out byte-swapped.
grep -q '_mem_field_op_name' "${f2p_dir}/src/fir2pyc/lower.py" \
  || pyc_die "fir2pyc at ${f2p_dir} lacks the BOOM lane naming (CISArch/fir2pyc PR #59); set FIR2PYC_DIR"
tools_dir="${PYC_ROOT_DIR}/designs/boom/tools"
fir="$(pyc_boom_fir)"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-1024}"
cxx="${CXX:-g++}"
cxx_opt="${PYC_OPT_CXX_OPT:--O1}"
out="${out:-$(pyc_out_root)/boom}"
mkdir -p "${out}"
out="$(cd -- "${out}" && pwd)"
mlir="${out}/BoomTrimHarness.mlir"
gen="${out}/BoomTrimHarness_gen.cpp"
exe="${out}/soc_run"

if ! skip skip-emit; then
  say "fir2pyc emit: ${fir}"
  rm -f "${mlir}"
  FIRTOOL="${FIRTOOL}" PYTHONPATH="${f2p_dir}/src" PYTHONDONTWRITEBYTECODE=1 \
    python3.11 -m fir2pyc.cli emit "${fir}" -o "${mlir}" > "${out}/emit.log" 2>&1 \
    || { tail -n 20 "${out}/emit.log" >&2; pyc_die "fir2pyc emit failed"; }
  tail -n 2 "${out}/emit.log"
fi
[[ -s "${mlir}" ]] || pyc_die "missing ${mlir}"

if ! skip skip-check; then
  say "instance result-type check"
  python3 "${tools_dir}/check_instance_result_types.py" "${mlir}" || pyc_die "result-type check FAILED"
fi

if ! skip skip-pycc; then
  say "pycc --emit=cpp"
  rm -f "${gen}"
  "${PYCC}" "${mlir}" --emit=cpp --logic-depth="${logic_depth}" -o "${gen}" \
    > "${out}/pycc_cpp.log" 2>&1 \
    || { tail -n 20 "${out}/pycc_cpp.log" >&2; pyc_die "pycc --emit=cpp failed"; }
  grep '^stats:' "${out}/pycc_cpp.log"
fi
[[ -s "${gen}" ]] || pyc_die "missing ${gen}"

say "g++ ${cxx_opt}: ${exe}"
rm -f "${exe}"
"${cxx}" ${cxx_opt} -std=c++17 -I"${tc_include}" -I"${out}" -o "${exe}" "${tools_dir}/soc_run.cpp" \
  > "${out}/build.log" 2>&1 || { tail -n 30 "${out}/build.log" >&2; pyc_die "driver build failed"; }

cat <<EOF
BOOM_FIR ${fir} sha256=$(sha256sum "${fir}" | cut -d' ' -f1)
BOOM_MLIR ${mlir} bytes=$(stat -c%s "${mlir}")
BOOM_CPP ${gen} bytes=$(stat -c%s "${gen}")
BOOM_BIN ${exe}
EOF
exit 0

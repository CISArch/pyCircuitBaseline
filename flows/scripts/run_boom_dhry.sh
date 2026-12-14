#!/usr/bin/env bash
# BOOM (BoomTrimHarness, imported via fir2pyc) Dhrystone one-shot flow:
# .fir -> pyc MLIR -> gen C++ -> g++ -> run -> tohost verdict (exit 0 = PASS).
# Toolchain: pyCircuit-ext-module-v2 pycc (see docs/baselines/boom.md).
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

repo_root="${PYC_ROOT_DIR}"
design_dir="${repo_root}/designs/boom"
out_dir="${design_dir}/out"
fir="${design_dir}/generated-fir/BoomTrimHarness.stripped.fir"
img="${design_dir}/programs/dhrystone.img"
top="BoomTrimHarness"

workspace_root="$(cd -- "${repo_root}/.." && pwd)"
pycc="${PYCC:-${workspace_root}/pyCircuit-ext-module-v2/build/bin/pycc}"
fir2pyc_root="${FIR2PYC_ROOT:-${workspace_root}/fir2pyc}"
v2_root="$(cd -- "$(dirname -- "${pycc}")/../.." && pwd)"
# BUILD_LOG verdict: state-loop ON g++ never finished (-O1 45min+ killed);
# default to the per-object lowering; STATE_LOOP_FLAG= (empty) restores ON.
state_loop_flag="${STATE_LOOP_FLAG---state-loop=false}"
case "${state_loop_flag}" in
  *state-loop=false*) gen_cpp="${out_dir}/gen_boom_nsl.cpp";;
  *)                  gen_cpp="${out_dir}/gen_boom.cpp";;
esac

[[ -x "${pycc}" ]] || pyc_die "pycc not executable: ${pycc} (set PYCC)"
[[ -f "${v2_root}/runtime/cpp/pyc_runtime.cpp" ]] || pyc_die "runtime not found under ${v2_root}/runtime"
[[ -d "${fir2pyc_root}/src/fir2pyc" ]] || pyc_die "fir2pyc not found: ${fir2pyc_root} (set FIR2PYC_ROOT)"
[[ -f "${fir}" ]] || pyc_die "missing input fir: ${fir}"
[[ -f "${img}" ]] || pyc_die "missing image: ${img}"
mkdir -p "${out_dir}"

echo "== [1/4] fir2pyc: .fir -> pyc MLIR =="
# No --stub-oversized-mems: AXI4RAM must map to real byte_mem or it never boots.
top_mlir="${out_dir}/top.mlir"
if [[ ! -f "${top_mlir}" ]]; then
  (cd -- "${fir2pyc_root}" && python3 -m src.fir2pyc.cli emit "${fir}" --top "${top}" -o "${top_mlir}")
fi

echo "== [2/4] pycc --emit=cpp --flatten ${state_loop_flag:-(state-loop on)} --logic-depth 1024 =="
if [[ ! -f "${gen_cpp}" ]]; then
  pycc_args=(--emit=cpp --flatten --logic-depth 1024 -o "${gen_cpp}")
  if [[ -n "${state_loop_flag}" ]]; then pycc_args+=("${state_loop_flag}"); fi
  "${pycc}" "${top_mlir}" "${pycc_args[@]}"
fi

echo "== [3/4] rename generated tick clash (CLINTClockSinkDomain port vs tick() alias) =="
# Idempotent, scoped to the single struct declaring the tick port wire.
sed -i '/pyc::cpp::Wire<1> tick{};/,/^};/ {
  s/void tick() { tick_compute(); }/void pyc_tick() { tick_compute(); }/
  s/^    tick();/    pyc_tick();/
}' "${gen_cpp}"
grep -q 'void pyc_tick() { tick_compute(); }' "${gen_cpp}" \
  || pyc_die "tick rename patch did not land in ${gen_cpp}"

echo "== [4/4] g++ + run dhrystone =="
sim="${out_dir}/boom_sim"
if [[ ! -x "${sim}" || "${gen_cpp}" -nt "${sim}" ]]; then
  g++ -O3 -std=c++20 -ftemplate-depth=4096 \
    -DBOOM_GEN_INCLUDE="\"$(basename -- "${gen_cpp}")\"" \
    -I "${out_dir}" -I "${v2_root}/runtime" \
    "${design_dir}/tools/driver_boom_dhry.cpp" \
    "${v2_root}/runtime/cpp/pyc_runtime.cpp" \
    -lpthread -o "${sim}"
fi
"${sim}" "${img}"

#!/usr/bin/env bash
# Build the RV32 Dhrystone image (once) and run it on one of the
# RV32IMC cores: ibex_small / ibex_maxperf / cv32e40p.
#
# Usage: run_rv32_dhrystone.sh --core <name> [--runs N] [--max-cycles N]
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"

core=""
runs=1000
max_cycles=2000000
while [[ $# -gt 0 ]]; do
  case "$1" in
    --core) core="$2"; shift 2;;
    --runs) runs="$2"; shift 2;;
    --max-cycles) max_cycles="$2"; shift 2;;
    *) pyc_die "unknown argument: $1";;
  esac
done
case "${core}" in
  ibex_small|ibex_maxperf|cv32e40p) ;;
  *) pyc_die "usage: run_rv32_dhrystone.sh --core <ibex_small|ibex_maxperf|cv32e40p>";;
esac

core_dir="${repo_root}/designs/${core}"
dhry_dir="${repo_root}/designs/rocket_hand/programs/dhrystone32"
memh="${dhry_dir}/dhrystone32.memh"
bin="${dhry_dir}/dhrystone32.bin"
gcc="${RISCV_GCC:-riscv64-unknown-elf-gcc}"
objcopy="${RISCV_OBJCOPY:-riscv64-unknown-elf-objcopy}"
out_root="$(pyc_out_root)/baselines/${core}"
build_dir="${out_root}/model"
mkdir -p "${out_root}/dhry32"

if [[ ! -f "${memh}" ]]; then
  command -v "${gcc}" >/dev/null || pyc_die "riscv gcc not found: ${gcc} (set RISCV_GCC)"
  "${gcc}" -march=rv32imc_zicsr -mabi=ilp32 -O2 -nostdlib -nostartfiles \
    -T "${dhry_dir}/link.ld" "${dhry_dir}/dhry_port.c" "${dhry_dir}/runtime.c" \
    "${dhry_dir}/start.S" -o "${dhry_dir}/dhrystone32.elf"
  "${objcopy}" -O binary "${dhry_dir}/dhrystone32.elf" "${bin}"
  python3 "${repo_root}/designs/ibex_small/tools/bin_to_memh.py" "${bin}" "${memh}"
fi

if [[ ! -f "${build_dir}/project_manifest.json" ]]; then
  rm -rf "${build_dir}"
  mkdir -p "${build_dir}"
  cd "${repo_root}"
  PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pycircuit.cli emit "designs/${core}/${core}.py" -o "${build_dir}/${core}.pyc"
  "${PYCC}" "${build_dir}/${core}.pyc" --emit=cpp --out-dir="${build_dir}/cpp" \
    --logic-depth=1024 --profile-json="${build_dir}/cpp_prof.json"
fi
model_cpp="$(find "${build_dir}/cpp" -name "*[.]cpp" | head -1)"
model_inc="$(dirname "${model_cpp}")"
model_hpp="$(find "${build_dir}/cpp" -name "*.hpp" | head -1)"
tc_include=""
rt_lib=""
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
for cand in "${tc_root}/include" "${tc_root}/install/include" \
            "${PYC_COMPILER_ROOT}/install/include" "${PYC_COMPILER_ROOT}/include" \
            "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/include" \
            "${PYC_COMPILER_ROOT}/runtime/cpp"; do
  if [[ -f "${cand}/cpp/pyc_sim.hpp" ]]; then tc_include="${cand}"; break; fi
done
for cand in "${tc_root}/lib64" "${tc_root}/install/lib64" \
            "${tc_root}/toolchain/install/lib64" \
            "${PYC_COMPILER_ROOT}/install/lib64" "${PYC_COMPILER_ROOT}/build/lib64" \
            "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/lib64"; do
  if [[ -f "${cand}/libpyc4_runtime.a" ]]; then rt_lib="${cand}/libpyc4_runtime.a"; break; fi
done
[[ -n "${tc_include}" ]] || pyc_die "runtime headers not found"
[[ -n "${rt_lib}" ]] || pyc_die "libpyc4_runtime.a not found"

harness_inc="${repo_root}/designs/ibex_small/tb"
exe="${out_root}/driver_dhry32"
g++ -std=c++17 -O1 -I "${tc_include}" -I "${model_inc}" -I "${harness_inc}" \
  -include "${model_hpp}" \
  "${repo_root}/designs/rocket_hand/tools/driver_dhry32.cpp" "${model_cpp}" \
  "${rt_lib}" -lpthread -DMODEL_CLASS="pyc::gen::${core}" \
  -o "${exe}"

"${exe}" --image "${memh}" --max-cycles "${max_cycles}" --runs "${runs}"

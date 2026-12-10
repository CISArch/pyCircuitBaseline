#!/usr/bin/env bash
# Build the standard-semantics Dhrystone image and run it on soc_vn_pipe.
# Env: DHRY_RUNS (default 1000), SOC_VN_PIPE_MAX_CYCLES (default 3000000).
# Verdict: driver exit code (0 = benchmark complete + globals pass).
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
baseline_dir="${repo_root}/designs/rocket_hand"
dhry_dir="${baseline_dir}/programs/dhrystone"
gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
objcopy="$(echo "${gcc}" | sed 's/gcc/objcopy/')"
out_root="$(pyc_out_root)/baselines/soc_vn_pipe"
mkdir -p "${out_root}/dhry"
dhry_runs="${DHRY_RUNS:-1000}"
max_cycles="${SOC_VN_PIPE_MAX_CYCLES:-3000000}"

# Frontend artifacts (device/modules/*.pyc) via cli build; the per-module C++
# emit is done separately on the inner module (this pycc vintage cannot
# resolve the private callee declaration from the wrapper module alone).
build_dir="${out_root}/model"
model_cpp="${build_dir}/device/cpp/SocVnPipe/SocVnPipe__p3a6a7e77.cpp"
if [[ ! -f "${model_cpp}" ]]; then
  rm -rf "${build_dir}"
  PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pycircuit.cli build "${baseline_dir}/tb/test_soc_vn_pipe.py" \
    --out-dir "${build_dir}" --target cpp --jobs 8 --logic-depth 4096 || true
  inner_pyc="${build_dir}/device/modules/SocVnPipe__p3a6a7e77.pyc"
  [[ -f "${inner_pyc}" ]] || pyc_die "frontend emit failed (${inner_pyc} missing)"
  "${PYCC}" "${inner_pyc}" --emit=cpp --build-profile=release --inline-policy=off \
    --out-dir "${build_dir}/device/cpp/SocVnPipe" \
    --probe-plan "${build_dir}/probe_plan.json" --observe-named demand \
    --logic-depth=4096
fi
[[ -f "${model_cpp}" ]] || pyc_die "SocVnPipe model cpp not found"
model_inc="$(dirname "${model_cpp}")"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
tc_include=""
rt_lib=""
for cand in "${tc_root}/include" "${tc_root}/install/include" "${tc_root}/toolchain/install/include" "${PYC_COMPILER_ROOT}/install/include" "${PYC_COMPILER_ROOT}/include" "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/include" "${PYC_COMPILER_ROOT}/runtime/cpp"; do
  if [[ -f "${cand}/cpp/pyc_sim.hpp" ]]; then tc_include="${cand}"; break; fi
done
for cand in "${tc_root}/lib64" "${tc_root}/install/lib64" "${tc_root}/toolchain/install/lib64" "${PYC_COMPILER_ROOT}/install/lib64" "${PYC_COMPILER_ROOT}/build/lib64" "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/lib64"; do
  if [[ -f "${cand}/libpyc4_runtime.a" ]]; then rt_lib="${cand}/libpyc4_runtime.a"; break; fi
done
[[ -n "${tc_include}" ]] || pyc_die "pycircuit runtime headers (cpp/pyc_sim.hpp) not found"
[[ -n "${rt_lib}" ]] || pyc_die "libpyc4_runtime.a not found"

for obj in start runtime dhry_port; do
  if [[ -f "${dhry_dir}/$obj.c" ]]; then src="${dhry_dir}/$obj.c"; else src="${dhry_dir}/$obj.S"; fi
  "${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
    -DDHRY_RUNS="${dhry_runs}" -c "$src" -o "${out_root}/dhry/$obj.o"
done
"${gcc}" -nostdlib -nostartfiles -march=rv64ima_zicsr -mabi=lp64 \
  -mcmodel=medany -O2 -T "${dhry_dir}/link.ld" \
  "${out_root}/dhry/start.o" "${out_root}/dhry/runtime.o" "${out_root}/dhry/dhry_port.o" \
  -o "${out_root}/dhry/dhrystone64_${dhry_runs}.elf"
"${objcopy}" -O binary "${out_root}/dhry/dhrystone64_${dhry_runs}.elf" "${out_root}/dhry/dhrystone64_${dhry_runs}.img"

g++ -std=c++17 -O1 -I "${tc_include}" -I "${model_inc}" \
  "${baseline_dir}/tools/driver_vn_pipe_dhry.cpp" "${model_cpp}" \
  "${rt_lib}" -lpthread \
  -o "${out_root}/driver_vn_pipe_dhry"
"${out_root}/driver_vn_pipe_dhry" "${out_root}/dhry/dhrystone64_${dhry_runs}.img" "${max_cycles}"

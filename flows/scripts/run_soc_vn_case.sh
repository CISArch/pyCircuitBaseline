#!/usr/bin/env bash
# Dual-backend soc_vn Dhrystone case: generated C++ driver, then Verilator tb.
# Both backends run the same image; exit 1 if either backend fails.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
baseline_dir="${repo_root}/designs/rocket_hand"
dhry_dir="${baseline_dir}/programs/dhrystone"
gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
objcopy="$(echo "${gcc}" | sed 's/gcc/objcopy/')"
out="$(pyc_out_root)/baselines/soc_vn_case"
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
# unified options (PYC_OPT_*, see monitor baselines/options.yaml)
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
cxx_opt="${PYC_OPT_CXX_OPT:--O3}"
verilator_opt="${PYC_OPT_VERILATOR_OPT:--O3}"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
extra_pycc_args="${PYC_OPT_EXTRA_PYCC_ARGS:-}"
dhry_runs="${PYC_OPT_RUN_DHRY_RUNS:-${DHRY_RUNS:-1000}}"
img="${out}/dhry/dhrystone64_${dhry_runs}.img"
mkdir -p "${out}/dhry" "${out}/model/device/verilog" "${out}/verilator"

for obj in start runtime dhry_port; do
  if [[ -f "${dhry_dir}/${obj}.c" ]]; then src="${dhry_dir}/${obj}.c"; else src="${dhry_dir}/${obj}.S"; fi
  "${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
    -DDHRY_RUNS="${dhry_runs}" -c "${src}" -o "${out}/dhry/${obj}.o" || pyc_die "image object ${obj} build failed"
done
"${gcc}" -nostdlib -nostartfiles -march=rv64ima_zicsr -mabi=lp64 \
  -mcmodel=medany -O2 -T "${dhry_dir}/link.ld" \
  "${out}/dhry/start.o" "${out}/dhry/runtime.o" "${out}/dhry/dhry_port.o" \
  -o "${out}/dhry/dhrystone64_${dhry_runs}.elf" || pyc_die "image link failed"
"${objcopy}" -O binary "${out}/dhry/dhrystone64_${dhry_runs}.elf" "${img}" || pyc_die "objcopy failed"

cpp_rc=0
if [[ ! -f "${out}/model/project_manifest.json" ]]; then
  rm -rf "${out}/model"
  PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pycircuit.cli build "${baseline_dir}/tb/test_soc_vn.py" \
    --out-dir "${out}/model" --target cpp --jobs "${jobs}" --logic-depth "${logic_depth}" || true
fi
model_cpp="$(find "${out}/model/device/cpp" -name 'SocVn*.cpp' 2>/dev/null | head -1)"
if [[ -z "${model_cpp}" ]]; then
  pyc_warn "generated C++ model not found under ${out}/model/device/cpp"
  cpp_rc=1
else
  tc_include=""
  rt_lib=""
  for cand in "${tc_root}/include" "${tc_root}/install/include" "${tc_root}/toolchain/install/include" "${PYC_COMPILER_ROOT:-}/install/include" "${PYC_COMPILER_ROOT:-}/include" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/include" "${PYC_COMPILER_ROOT:-}/runtime/cpp"; do
    if [[ -f "${cand}/cpp/pyc_sim.hpp" ]]; then tc_include="${cand}"; break; fi
  done
  for cand in "${tc_root}/lib" "${tc_root}/lib64" "${tc_root}/install/lib" "${tc_root}/install/lib64" "${tc_root}/toolchain/install/lib" "${tc_root}/toolchain/install/lib64" "${PYC_COMPILER_ROOT:-}/install/lib" "${PYC_COMPILER_ROOT:-}/install/lib64" "${PYC_COMPILER_ROOT:-}/build/lib" "${PYC_COMPILER_ROOT:-}/build/lib64" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/lib" "${PYC_COMPILER_ROOT:-}/.pycircuit_out/toolchain/install/lib64"; do
    if [[ -f "${cand}/libpyc4_runtime.a" ]]; then rt_lib="${cand}/libpyc4_runtime.a"; break; fi
  done
  if [[ -z "${tc_include}" || -z "${rt_lib}" ]]; then
    pyc_warn "pycircuit runtime headers or libpyc4_runtime.a not found"
    cpp_rc=1
  else
    g++ -std=c++17 ${cxx_opt} -I "${tc_include}" -I "$(dirname "${model_cpp}")" \
      "${baseline_dir}/tools/driver_vn_dhry_timed.cpp" "${model_cpp}" \
      "${rt_lib}" -lpthread \
      -o "${out}/driver_case_cpp" || cpp_rc=1
    if [[ "${cpp_rc}" -eq 0 ]]; then
      "${out}/driver_case_cpp" "${img}" || cpp_rc=$?
    fi
  fi
fi

vl_rc=0
design_pyc="${out}/model/device/design.pyc"
vl_top="${out}/model/device/verilog/TestSocVn.v"
if [[ ! -f "${design_pyc}" ]]; then
  pyc_warn "frontend emit failed (${design_pyc} missing)"
  vl_rc=1
else
  "${PYCC}" "${design_pyc}" --emit=verilog --flatten \
    -o "${vl_top}" --logic-depth="${logic_depth}" ${extra_pycc_args} || vl_rc=1
fi
if [[ "${vl_rc}" -eq 0 ]]; then
  verilator_bin="${VERILATOR:-verilator}"
  "${verilator_bin}" --cc --exe --build --top-module TestSocVn \
    -Wno-fatal ${verilator_opt} -j "${jobs}" --Mdir "${out}/verilator" \
    -I"${tc_root}/include/verilog" \
    "${vl_top}" "${baseline_dir}/tools/tb_verilator_vn.cpp" \
    -CFLAGS "-std=c++17 ${cxx_opt}" -o soc_vn_case_verilator || vl_rc=1
fi
if [[ "${vl_rc}" -eq 0 ]]; then
  "${out}/verilator/soc_vn_case_verilator" "${img}" "${dhry_runs}" || vl_rc=$?
fi

if [[ "${cpp_rc}" -ne 0 || "${vl_rc}" -ne 0 ]]; then
  pyc_warn "soc_vn case failed (cpp rc=${cpp_rc}, verilator rc=${vl_rc})"
  exit 1
fi

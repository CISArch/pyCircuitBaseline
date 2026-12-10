#!/usr/bin/env bash
# Build the soc_vn_pipe Verilator model (flattened Verilog emit) and run the
# Dhrystone benchmark on it. Env: DHRY_RUNS (default 1000).
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
baseline_dir="${repo_root}/designs/rocket_hand"
dhry_dir="${baseline_dir}/programs/dhrystone"
gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
objcopy="$(echo "${gcc}" | sed 's/gcc/objcopy/')"
out_root="$(pyc_out_root)/baselines/soc_vn_pipe"
dhry_runs="${DHRY_RUNS:-1000}"
max_cycles="${SOC_VN_PIPE_MAX_CYCLES:-3000000}"
vl_dir="${out_root}/model/device/verilog_pipe"
vl_top="${vl_dir}/TestSocVnPipe.v"

# Frontend artifacts via cli build (wrapper-module pycc failure tolerated).
build_dir="${out_root}/model"
if [[ ! -f "${build_dir}/device/design.pyc" ]]; then
  rm -rf "${build_dir}"
  PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
    python3 -m pycircuit.cli build "${baseline_dir}/tb/test_soc_vn_pipe.py" \
    --out-dir "${build_dir}" --target cpp --jobs 8 --logic-depth 4096 || true
fi
[[ -f "${build_dir}/device/design.pyc" ]] || pyc_die "frontend emit failed (design.pyc missing)"
mkdir -p "${vl_dir}"
"${PYCC}" "${build_dir}/device/design.pyc" --emit=verilog --flatten \
  -o "${vl_top}" --logic-depth=4096

verilator_bin="${VERILATOR:-verilator}"
mkdir -p "${out_root}/verilator"
"${verilator_bin}" --cc --exe --build --top-module TestSocVnPipe \
  -Wno-fatal -O3 -j "${PYC_SIM_JOBS:-8}" --Mdir "${out_root}/verilator" \
  -I"$(pyc_toolchain_root 2>/dev/null || echo "")/include/verilog" \
  "${vl_top}" \
  "${baseline_dir}/tools/tb_verilator_vn_pipe.cpp" \
  -CFLAGS "-std=c++17 -O2" -o soc_vn_pipe_verilator

for obj in start runtime dhry_port; do
  if [[ -f "${dhry_dir}/$obj.c" ]]; then src="${dhry_dir}/$obj.c"; else src="${dhry_dir}/$obj.S"; fi
  "${gcc}" -march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany -O2 \
    -DDHRY_RUNS="${dhry_runs}" -c "$src" -o "${out_root}/dhry/${obj}_${dhry_runs}_vl.o"
done
"${gcc}" -nostdlib -nostartfiles -march=rv64ima_zicsr -mabi=lp64 \
  -mcmodel=medany -O2 -T "${dhry_dir}/link.ld" \
  "${out_root}/dhry/start_${dhry_runs}_vl.o" "${out_root}/dhry/runtime_${dhry_runs}_vl.o" \
  "${out_root}/dhry/dhry_port_${dhry_runs}_vl.o" \
  -o "${out_root}/dhry/dhrystone64_${dhry_runs}_vl.elf"
"${objcopy}" -O binary "${out_root}/dhry/dhrystone64_${dhry_runs}_vl.elf" \
  "${out_root}/dhry/dhrystone64_${dhry_runs}_vl.img"

"${out_root}/verilator/soc_vn_pipe_verilator" \
  "${out_root}/dhry/dhrystone64_${dhry_runs}_vl.img" "${dhry_runs}" "${max_cycles}"

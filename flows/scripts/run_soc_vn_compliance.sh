#!/usr/bin/env bash
# Build the soc_vn model, compile the C++ drivers, and run the official
# riscv-tests compliance suite (rv64ui/rv64um/rv64ua p-series).
#
# Env:
#   RISCV_TESTS_DIR    riscv-tests checkout with isa/ and env/ (default /tmp/riscv-tests)
#   RISCV_GCC          riscv64-unknown-elf-gcc
#   SOC_VN_MAX_CYCLES  per-test cycle budget (default 20000)
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
baseline_dir="${repo_root}/designs/baselines/rocketchip"
rvt_dir="${baseline_dir}/programs/rvt"
tests_dir="${RISCV_TESTS_DIR:-/tmp/riscv-tests}"
gcc="${RISCV_GCC:-riscv64-unknown-elf-gcc}"
objcopy="${RISCV_GCC:-riscv64-unknown-elf-objcopy}"
objcopy="${objcopy/gcc/objcopy}"
max_cycles="${SOC_VN_MAX_CYCLES:-20000}"
out_root="$(pyc_out_root)/baselines/soc_vn"
mkdir -p "${out_root}"

[[ -d "${tests_dir}/isa" ]] || pyc_die "riscv-tests not found at ${tests_dir} (clone https://github.com/riscv/riscv-tests and git submodule update --init env)"
command -v "${gcc}" >/dev/null || pyc_die "riscv gcc not found: ${gcc}"

tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
tc_include=""
rt_lib=""
for cand in "${tc_root}/include" "${tc_root}/install/include" \
            "${PYC_COMPILER_ROOT}/install/include" "${PYC_COMPILER_ROOT}/include" \
            "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/include" \
            "${PYC_COMPILER_ROOT}/runtime/cpp"; do
  if [[ -f "${cand}/cpp/pyc_sim.hpp" ]]; then tc_include="${cand}"; break; fi
done
for cand in "${tc_root}/lib64" "${tc_root}/install/lib64" \
            "${PYC_COMPILER_ROOT}/install/lib64" "${PYC_COMPILER_ROOT}/build/lib64" \
            "${PYC_COMPILER_ROOT}/.pycircuit_out/toolchain/install/lib64"; do
  if [[ -f "${cand}/libpyc4_runtime.a" ]]; then rt_lib="${cand}/libpyc4_runtime.a"; break; fi
done
[[ -n "${tc_include}" ]] || pyc_die "pycircuit runtime headers (cpp/pyc_sim.hpp) not found"
[[ -n "${rt_lib}" ]] || pyc_die "libpyc4_runtime.a not found"

build_dir="${out_root}/model"
rm -rf "${build_dir}"
PYTHONPATH="$(pyc_pythonpath)" PYTHONDONTWRITEBYTECODE=1 \
  python3 -m pycircuit.cli build "${baseline_dir}/tb/test_soc_vn.py" \
  --out-dir "${build_dir}" --target cpp --jobs 8 --logic-depth 4096
model_cpp="$(find "${build_dir}/device/cpp" -name "SocVn*.cpp" | head -1)"
model_inc="$(dirname "${model_cpp}")"
[[ -n "${model_cpp}" ]] || pyc_die "SocVn model cpp not found"

drv_bin="${out_root}/driver_rvt"
g++ -std=c++17 -O1 -I "${tc_include}" -I "${model_inc}" \
  "${baseline_dir}/tools/driver_rvt.cpp" "${model_cpp}" \
  "${rt_lib}" -lpthread -o "${drv_bin}"

cp "${rvt_dir}/link.ld" "${out_root}/link.ld"

pass=0; fail=0; skipped=0; failed=""
for suite in rv64ui rv64um rv64ua; do
  for f in "${tests_dir}/isa/${suite}"/*.S; do
    t=$(basename "$f" .S)
    elf="${out_root}/${suite}_${t}.elf"
    img="${out_root}/${suite}_${t}.img"
    if ! "${gcc}" -march=rv64ima_zicsr -mabi=lp64 -nostdlib -nostartfiles \
        -I "${tests_dir}/env/p" -I "${tests_dir}/isa/macros/scalar" \
        -T "${out_root}/link.ld" "$f" -o "$elf" 2>"${out_root}/${t}.cc.err"; then
      echo "$suite/$t COMPILE_SKIP"; skipped=$((skipped+1)); continue
    fi
    "${objcopy}" -O binary "$elf" "$img"
    if "${drv_bin}" "$img" "${max_cycles}" >/dev/null 2>&1; then
      pass=$((pass+1)); echo "$suite/$t PASS";
    else
      fail=$((fail+1)); failed="$failed $suite/$t"; echo "$suite/$t FAIL";
    fi
  done
done
echo "=================================="
echo "soc_vn riscv-tests: PASS=$pass FAIL=$fail SKIP=$skipped"
[[ -n "$failed" ]] && echo "failed:$failed"
[[ "$fail" -eq 0 ]]

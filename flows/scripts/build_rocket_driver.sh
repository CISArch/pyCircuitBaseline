#!/usr/bin/env bash
# Compile the direct-load bench driver against a pycc-generated C++ model.
#   build_rocket_driver.sh <model-cpp-dir> <output-binary>
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

model_dir="${1:?usage: build_rocket_driver.sh <model-cpp-dir> <output-binary>}"
out_bin="${2:?usage: build_rocket_driver.sh <model-cpp-dir> <output-binary>}"
src="${PYC_ROOT_DIR}/designs/rocket/tools/driver_bench.cpp"
jobs="${PYC_OPT_BUILD_JOBS:-${PYC_SIM_JOBS:-8}}"
cxx_opt="${PYC_OPT_CXX_OPT:--O2}"

pyc_find_pycc
tc_root="${PYC_TOOLCHAIN_ROOT:-$(pyc_toolchain_root 2>/dev/null || true)}"
tc_include="${tc_root}/include"
rt_lib=""
for cand in "${tc_root}/lib64/libpyc4_runtime.a" "${tc_root}/lib/libpyc4_runtime.a"; do
  [[ -f "${cand}" ]] && { rt_lib="${cand}"; break; }
done
[[ -f "${tc_include}/cpp/pyc_sim.hpp" ]] || pyc_die "pycircuit runtime headers not found (set PYC_TOOLCHAIN_ROOT)"
[[ -n "${rt_lib}" ]] || pyc_die "libpyc4_runtime.a not found"
[[ -d "${model_dir}" ]] || pyc_die "model dir not found: ${model_dir}"

obj_dir="$(dirname -- "${out_bin}")/obj"
if [[ -x "${out_bin}" && -z "$(find "${model_dir}" -maxdepth 1 -name '*.cpp' -newer "${out_bin}" -print -quit)" && "${src}" -ot "${out_bin}" ]]; then
  exit 0
fi

mkdir -p "${obj_dir}"
compile_one() {
  local f="$1"
  g++ -std=c++20 ${cxx_opt} -I"${tc_include}" -I"${model_dir}" -c "${f}" -o "${obj_dir}/$(basename -- "${f}").o" \
    2> "${obj_dir}/$(basename -- "${f}").log" || { echo "FAIL ${f}" >&2; tail -n 5 "${obj_dir}/$(basename -- "${f}").log" >&2; }
}
export -f compile_one
export tc_include model_dir obj_dir cxx_opt

find "${model_dir}" -maxdepth 1 -name '*.cpp' -print0 | xargs -0 -P "${jobs}" -n 1 bash -c 'compile_one "$1"' _
compile_one "${src}"
want=$(( $(find "${model_dir}" -maxdepth 1 -name '*.cpp' | wc -l) + 1 ))
got=$(ls "${obj_dir}"/*.o 2>/dev/null | wc -l)
[[ "${want}" -eq "${got}" ]] || pyc_die "model compile failed (${got}/${want} objects, see ${obj_dir}/*.log)"

g++ -std=c++20 ${cxx_opt} "${obj_dir}"/*.o -L"$(dirname "${rt_lib}")" -lpyc4_runtime -lpthread -o "${out_bin}" \
  || pyc_die "driver link failed"

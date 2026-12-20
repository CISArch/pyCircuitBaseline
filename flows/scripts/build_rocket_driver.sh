#!/usr/bin/env bash
# Compile the direct-load bench driver against a pycc-generated C++ model.
#   build_rocket_driver.sh <model-cpp-dir> <output-binary>
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

model_dir="${1:?usage: build_rocket_driver.sh <model-cpp-dir> <output-binary>}"
out_bin="${2:?usage: build_rocket_driver.sh <model-cpp-dir> <output-binary>}"
mode="${3:-bench}"
case "${mode}" in
  bench) src="${PYC_ROOT_DIR}/designs/rocket/tools/driver_bench.cpp"; extra_src="";;
  dtm)   src="${PYC_ROOT_DIR}/designs/rocket/tools/driver_dtm.cpp"
         extra_src="${PYC_ROOT_DIR}/designs/rocket/tools/simdtm_dmi.cpp";;
  *) pyc_die "unknown driver mode: ${mode} (bench|dtm)";;
esac
extra_flags="-I${PYC_ROOT_DIR}/designs/rocket/tools"
link_flags=""
if [[ "${mode}" == "dtm" ]]; then
  : "${PYC_FESVR_INC:?set PYC_FESVR_INC to the dir containing fesvr/dtm.h}"
  : "${PYC_FESVR_LIBDIR:?set PYC_FESVR_LIBDIR to the dir containing libfesvr.a}"
  extra_flags+=" -I${PYC_FESVR_INC}"
  link_flags="-L${PYC_FESVR_LIBDIR} -lfesvr"
fi
jobs="${PYC_OPT_BUILD_JOBS:-$(nproc)}"
cxx_opt="${PYC_OPT_CXX_OPT:--O3} -DNDEBUG"
pgo_mode="${PYC_PGO:-0}"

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
ccache_bin="$(command -v ccache || true)"
if [[ -x "${out_bin}" && -z "$(find "${model_dir}" -maxdepth 1 -name '*.cpp' -newer "${out_bin}" -print -quit)" && "${src}" -ot "${out_bin}" ]] \
   && [[ -z "${extra_src}" || "${extra_src}" -ot "${out_bin}" ]]; then
  [[ "${pgo_mode}" != "1" || -f "${out_bin}.pgo_done" ]] && exit 0
fi

mkdir -p "${obj_dir}"
pgo_dir="$(dirname -- "${out_bin}")/pgo_profile"
pgo_flags=""
if [[ "${pgo_mode}" == "1" && "${mode}" == "bench" ]]; then
  rm -rf "${pgo_dir}"
  rm -f "${obj_dir}"/*.o "${obj_dir}"/*.log
  mkdir -p "${pgo_dir}"
  pgo_flags="-fprofile-generate=${pgo_dir}"
fi
compile_one() {
  local f="$1"
  ${ccache_bin:+"${ccache_bin}"} g++ -std=c++20 ${cxx_opt} ${pgo_flags} -I"${tc_include}" -I"${model_dir}" ${extra_flags} -c "${f}" -o "${obj_dir}/$(basename -- "${f}").o" \
    2> "${obj_dir}/$(basename -- "${f}").log" || { echo "FAIL ${f}" >&2; tail -n 5 "${obj_dir}/$(basename -- "${f}").log" >&2; }
}
export -f compile_one
export tc_include model_dir obj_dir cxx_opt extra_flags ccache_bin pgo_flags

find "${model_dir}" -maxdepth 1 -name '*.cpp' -print0 | xargs -0 -P "${jobs}" -n 1 bash -c 'compile_one "$1"' _
compile_one "${src}"
[[ -z "${extra_src}" ]] || compile_one "${extra_src}"
extra_n=0
[[ -z "${extra_src}" ]] || extra_n=1
want=$(( $(find "${model_dir}" -maxdepth 1 -name '*.cpp' | wc -l) + 1 + extra_n ))
got=$(ls "${obj_dir}"/*.o 2>/dev/null | wc -l)
[[ "${want}" -eq "${got}" ]] || pyc_die "model compile failed (${got}/${want} objects, see ${obj_dir}/*.log)"

if [[ -n "${pgo_flags}" ]]; then
  train_bin="${out_bin}.pgo_train"
  g++ -std=c++20 ${cxx_opt} ${pgo_flags} "${obj_dir}"/*.o -L"$(dirname "${rt_lib}")" -lpyc4_runtime ${link_flags} -lpthread -o "${train_bin}" \
    || pyc_die "pgo train link failed"
  img_dir="$(dirname -- "${out_bin}")"
  for train_bench in multiply dhrystone; do
    [[ -f "${img_dir}/${train_bench}.img" ]] || continue
    PYC_CASE_BUDGET_MS="${PYC_PGO_TRAIN_BUDGET_MS:-30000}" PYC_CASE_WARMUP_MS=0 \
      timeout --kill-after=5s 90s "${train_bin}" "${img_dir}/${train_bench}.img" 1000000000 "${train_bench}" \
      > "${img_dir}/pgo_train_${train_bench}.log" 2>&1
  done
  pgo_flags="-fprofile-use=${pgo_dir} -fprofile-correction -Wno-error=coverage-mismatch"
  ccache_bin=""
  rm -f "${obj_dir}"/*.o
  export pgo_flags ccache_bin
  find "${model_dir}" -maxdepth 1 -name '*.cpp' -print0 | xargs -0 -P "${jobs}" -n 1 bash -c 'compile_one "$1"' _
  compile_one "${src}"
  [[ -z "${extra_src}" ]] || compile_one "${extra_src}"
  want=$(( $(find "${model_dir}" -maxdepth 1 -name '*.cpp' | wc -l) + 1 + extra_n ))
  got=$(ls "${obj_dir}"/*.o 2>/dev/null | wc -l)
  [[ "${want}" -eq "${got}" ]] || pyc_die "model compile failed (${got}/${want} objects, see ${obj_dir}/*.log)"
  missing=$(grep -l 'profile count data file not found' "${obj_dir}"/*.log 2>/dev/null | wc -l)
  echo "PGO: profile=${pgo_dir} objects_without_profile=${missing}" >&2
  touch "${out_bin}.pgo_done"
fi

g++ -std=c++20 ${cxx_opt} "${obj_dir}"/*.o -L"$(dirname "${rt_lib}")" -lpyc4_runtime ${link_flags} -lpthread -o "${out_bin}" \
  || pyc_die "driver link failed"

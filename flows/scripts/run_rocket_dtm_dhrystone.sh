#!/usr/bin/env bash
# DTM path for dhrystone / test images: build the dtm variant (SimDTM kept as a
# pyc.ext_module) and run the image over DMI, the way the rocket-chip Verilator
# testbench does. Produces the reference iosuccess/exit_code/mcycle/minstret.
#
#   PYC_FESVR_INC=<dir with fesvr/dtm.h> \
#   PYC_FESVR_LIBDIR=<dir with libfesvr.a> \
#     run_rocket_dtm_dhrystone.sh <elf> [max-cycles]
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

elf="${1:?usage: run_rocket_dtm_dhrystone.sh <elf> [max-cycles]}"
max_cycles="${2:-2000000}"
case="${PYC_DTM_CASE:-dhrystone}"

pyc_find_pycc
out="${PYC_ROCKET_OUT:-$(pyc_out_root)/rocket}"
"${PYC_ROOT_DIR}/flows/scripts/build_rocket.sh" --variant dtm --out-dir "${out}" || pyc_die "dtm model build failed"
model_dir="${out}/dtm/model/device/cpp"
driver="${out}/driver_dtm"
"${PYC_ROOT_DIR}/flows/scripts/build_rocket_driver.sh" "${model_dir}" "${driver}" dtm || pyc_die "dtm driver build failed"
"${driver}" "${max_cycles}" "${elf}" "${case}"

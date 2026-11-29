#!/usr/bin/env bash
# Unified entry point for the pyCircuitBaseline cores.
#
# Usage:
#   run_baseline.sh --core <name> --test dhrystone
#   run_baseline.sh --core rocketchip --test compliance
#
# Cores:   rocketchip | ibex_small | ibex_maxperf | cv32e40p
# Tests:   dhrystone (all cores), compliance (rocketchip only)
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"

core=""
test_name="dhrystone"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --core) core="$2"; shift 2;;
    --test) test_name="$2"; shift 2;;
    *) pyc_die "unknown argument: $1";;
  esac
done
case "${core}" in
  rocketchip|ibex_small|ibex_maxperf|cv32e40p) ;;
  *) pyc_die "usage: run_baseline.sh --core <rocketchip|ibex_small|ibex_maxperf|cv32e40p> [--test dhrystone|compliance]";;
esac

scripts_dir="${repo_root}/flows/scripts"
case "${core}-${test_name}" in
  rocketchip-dhrystone)  exec bash "${scripts_dir}/run_soc_vn_dhrystone.sh";;
  rocketchip-compliance) exec bash "${scripts_dir}/run_soc_vn_compliance.sh";;
  *-dhrystone)           exec bash "${scripts_dir}/run_rv32_dhrystone.sh" --core "${core}";;
  *) pyc_die "test `${test_name}` is not available for core `${core}` (rocketchip supports dhrystone|compliance)";;
esac

#!/usr/bin/env bash
# Bench cases of the Rocket baseline on BOOM. The design is the upstream
# rocket-chip TestHarness with a BOOM tile (designs/boom/spec.json), generated
# by build_boom_fir.sh on first use; the models, drivers and the reference
# backend are those of run_rocket_bench_case.sh, which runs the case.
#
#   run_boom_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median>
#         [--with-chisel] [--max-cycles N]
#
# Other arguments are passed to run_rocket_bench_case.sh.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[boombench] $*" >&2; }

usage() {
  cat >&2 <<'EOF2'
usage: run_boom_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median>
         [--with-chisel] [--max-cycles N]
EOF2
}

bench=""
need_value() { [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }; }
args=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) need_value "$@"; bench="$2"; args+=("$1" "$2"); shift 2;;
    -h|--help) usage; exit 0;;
    *) args+=("$1"); shift;;
  esac
done
[[ -n "${bench}" ]] || { usage; pyc_die "--bench is required"; }

export ROCKET_FIR
ROCKET_FIR="$(pyc_boom_fir)" || exit 1
export ROCKET_SPEC="${PYC_ROOT_DIR}/designs/boom/spec.json"
export ROCKET_OUT="$(pyc_out_root)/boom/rocket"
export BENCH_CASE_DIR="boom_bench_case"

exec bash "${PYC_ROOT_DIR}/flows/scripts/run_rocket_bench_case.sh" "${args[@]}"

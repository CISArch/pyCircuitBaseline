#!/usr/bin/env bash
# Route one bench case: rocket SoC by default; PYC_OPT_CORE selects an RV32
# core (ibex_small|ibex_maxperf|cv32e40p) and must be set explicitly for it.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[benchcase] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: run_bench_case.sh --bench <coremark|mm|multiply|qsort|median>
         [--max-cycles N]
         PYC_OPT_CORE selects the DUT: rocket (default) or an RV32 core.
EOF
}

bench=""
extra=()
need_value() {
  [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }
}
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bench) need_value "$@"; bench="$2"; shift 2;;
    --max-cycles) extra+=("$1" "$2"); shift 2;;
    -h|--help) usage; exit 0;;
    *) extra+=("$1"); shift;;
  esac
done
[[ -n "${bench}" ]] || { usage; pyc_die "--bench is required"; }
core="${PYC_OPT_CORE:-rocket}"
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
case "${core}" in
  rocket)
    exec bash "${here}/run_rocket_bench_case.sh" --bench "${bench}" ${extra[@]+"${extra[@]}"} ;;
  ibex_small|ibex_maxperf|cv32e40p)
    exec bash "${here}/run_rv32_bench_case.sh" --core "${core}" --bench "${bench}" ${extra[@]+"${extra[@]}"} ;;
  *)
    pyc_die "PYC_OPT_CORE must be rocket|ibex_small|ibex_maxperf|cv32e40p (got: ${core})" ;;
esac
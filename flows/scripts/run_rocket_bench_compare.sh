#!/usr/bin/env bash
# Run the six RV64 bench cases on the pyCircuit C++ model, the pyCircuit
# Verilator model and the Chisel/firtool Verilator reference, then summarize
# their functional and throughput comparison.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rocket-compare] $*" >&2; }

cases="dhrystone coremark mm multiply qsort median"
repeat=1
output=""
max_cycles=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --cases) cases="$2"; shift 2;;
    --repeat) repeat="$2"; shift 2;;
    --output) output="$2"; shift 2;;
    --max-cycles) max_cycles="$2"; shift 2;;
    -h|--help) echo "usage: $0 [--cases 'a b c'] [--repeat N] [--output FILE] [--max-cycles N]"; exit 0;;
    *) echo "unknown argument: $1" >&2; exit 2;;
  esac
done

out_dir="$(pyc_out_root)/rocket/compare"
mkdir -p "${out_dir}"
[[ -n "${output}" ]] || output="${out_dir}/rocket_bench_compare.jsonl"
: > "${output}"

for round in $(seq 1 "${repeat}"); do
  for bench in ${cases}; do
    log="${out_dir}/case-${bench}-r${round}.log"
    say "round ${round}/${repeat}: ${bench}"
    args=(--bench "${bench}" --with-chisel)
    [[ -n "${max_cycles}" ]] && args+=(--max-cycles "${max_cycles}")
    "${PYC_ROOT_DIR}/flows/scripts/run_rocket_bench_case.sh" "${args[@]}" > "${log}" 2>&1
    rc=$?
    if ! grep -q '^AUTO_PERF_RESULT ' "${log}"; then
      say "${bench} round ${round} produced no AUTO_PERF_RESULT (rc=${rc}, log=${log})"
    fi
    grep '^AUTO_PERF_RESULT ' "${log}" | sed 's/^AUTO_PERF_RESULT //' >> "${output}"
  done
done

python3 "${PYC_ROOT_DIR}/flows/tools/summarize_rocket_bench_compare.py" \
  "${output}" --markdown "${out_dir}/rocket_bench_compare.md"

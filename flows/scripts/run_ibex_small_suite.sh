#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
pyc_find_pycc

suite_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-ibex-small-suite}"
suite_dir="$(pyc_out_root)/baselines/ibex-small/${suite_id}"
perf_iterations="${PYC_IBEX_SUITE_PERF_ITERATIONS:-20000}"
perf_repeats="${PYC_IBEX_SUITE_PERF_REPEATS:-5}"
mkdir -p "${suite_dir}"

run_program() {
  local program="$1"
  local cause="$2"
  local iterations="$3"
  local long_iterations="$4"
  local run_id="${suite_id}-${program}"
  pyc_log "suite=${suite_id} program=${program} expected-cause=${cause}"
  PYC_GATE_RUN_ID="${run_id}" \
  PYC_IBEX_PROGRAM="${program}" \
  PYC_IBEX_EXPECTED_TRAP_CAUSE="${cause}" \
  PYC_IBEX_ITERATIONS="${iterations}" \
  PYC_IBEX_PERF_ITERATIONS="${long_iterations}" \
  PYC_IBEX_PERF_REPEATS="${perf_repeats}" \
  PYC_IBEX_MAX_CYCLES="${PYC_IBEX_SUITE_MAX_CYCLES:-100000}" \
    bash "${PYC_ROOT_DIR}/flows/scripts/run_ibex_small.sh" \
      | tee "${suite_dir}/${program}.log"
}

run_program rv32i_smoke 3 0 0
run_program rv32m_smoke 3 0 0
run_program zicsr_smoke 3 0 0
run_program zicsr_illegal 2 0 0
run_program zca_smoke 3 0 0
run_program zca_illegal 2 0 0
run_program perf_mix 3 64 "${perf_iterations}"

python3 - "${suite_dir}" "${suite_id}" "${perf_iterations}" "${perf_repeats}" <<'PY'
import json
import sys
from pathlib import Path

suite_dir = Path(sys.argv[1])
suite_id = sys.argv[2]
perf_iterations = int(sys.argv[3])
perf_repeats = int(sys.argv[4])
root = suite_dir.parent
programs = (
    "rv32i_smoke",
    "rv32m_smoke",
    "zicsr_smoke",
    "zicsr_illegal",
    "zca_smoke",
    "zca_illegal",
    "perf_mix",
)
summary = {
    "status": "pass",
    "suite_id": suite_id,
    "perf_iterations": perf_iterations,
    "perf_repeats": perf_repeats,
    "programs": {},
}
for program in programs:
    path = root / f"{suite_id}-{program}" / "summary.json"
    if not path.is_file():
        raise SystemExit(f"missing suite result: {path}")
    result = json.loads(path.read_text(encoding="utf-8"))
    if result.get("status") != "pass" or result.get("equivalence", {}).get("status") != "pass":
        raise SystemExit(f"failed suite result: {path}")
    summary["programs"][program] = result
(suite_dir / "suite_summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(suite_dir / "suite_summary.json")
PY

pyc_log "Ibex-small suite passed: ${suite_dir}/suite_summary.json"

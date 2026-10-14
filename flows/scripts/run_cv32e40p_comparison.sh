#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

image="${PYC_CPU_BASELINE_IMAGE:-pycircuit-llvm19:ssq-20260812}"
if [[ "${PYC_CPU_BASELINE_IN_CONTAINER:-0}" != "1" ]]; then
  command -v docker >/dev/null 2>&1 || pyc_die "missing docker"
  docker run --rm --user "$(id -u):$(id -g)" \
    -v "${PYC_ROOT_DIR}:${PYC_ROOT_DIR}" -w "${PYC_ROOT_DIR}" \
    -e PYC_CPU_BASELINE_IN_CONTAINER=1 \
    -e PYC_CPU_BASELINE_IMAGE="${image}" \
    -e PYC_GATE_RUN_ID="${PYC_GATE_RUN_ID:-}" \
    -e PYC_CV32E40P_COMPARE_ITERATIONS="${PYC_CV32E40P_COMPARE_ITERATIONS:-20000}" \
    -e PYC_CV32E40P_COMPARE_REPEATS="${PYC_CV32E40P_COMPARE_REPEATS:-5}" \
    -e PYC_CV32E40P_SMOKE_ITERATIONS="${PYC_CV32E40P_SMOKE_ITERATIONS:-64}" \
    -e PYC_CV32E40P_BENCH_CPU="${PYC_CV32E40P_BENCH_CPU:-}" \
    -e PYC_CV32E40P_MAX_CYCLES="${PYC_CV32E40P_MAX_CYCLES:-100000000}" \
    -e PYC_SIM_JOBS="${PYC_SIM_JOBS:-8}" \
    "${image}" bash "$0"
  exit $?
fi

pyc_find_pycc
baseline_dir="${PYC_ROOT_DIR}/designs/baselines/cv32e40p"
shared_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"
upstream_dir="${PYC_CV32E40P_OFFICIAL_DIR:-${PYC_ROOT_DIR}/temp/cv32e40p-official}"
upstream_tag="cv32e40p_v1.8.3"
upstream_commit="360d272898d81806be3377193870dbf83a3ea79f"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-cv32e40p-comparison}"
out_root="$(pyc_out_root)/baselines/cv32e40p-comparison"
out_dir="${out_root}/${run_id}"
generated_id="${run_id}-generated"
generated_dir="$(pyc_out_root)/baselines/cv32e40p/${generated_id}"
program_dir="$(pyc_out_root)/cv32e40p/programs"
handwritten_exe="${out_dir}/cv32e40p_handwritten"
official_build="${out_root}/official-build"
official_exe="${official_build}/cv32e40p_official"
iterations="${PYC_CV32E40P_COMPARE_ITERATIONS:-20000}"
repeats="${PYC_CV32E40P_COMPARE_REPEATS:-5}"
smoke_iterations="${PYC_CV32E40P_SMOKE_ITERATIONS:-64}"
max_cycles="${PYC_CV32E40P_MAX_CYCLES:-100000000}"
bench_cpu="${PYC_CV32E40P_BENCH_CPU:-}"

(( iterations > 0 && repeats > 0 && smoke_iterations > 0 )) || \
  pyc_die "iterations, repeats, and smoke iterations must be positive"
[[ -d "${upstream_dir}/.git" ]] || pyc_die \
  "missing official CV32E40P checkout at ${upstream_dir}"
[[ "$(git -C "${upstream_dir}" rev-parse HEAD)" == "${upstream_commit}" ]] || \
  pyc_die "official CV32E40P checkout must be pinned at ${upstream_commit}"
[[ "$(git -C "${upstream_dir}" describe --tags --exact-match HEAD)" == "${upstream_tag}" ]] || \
  pyc_die "official CV32E40P checkout must resolve to ${upstream_tag}"
mkdir -p "${out_dir}" "${official_build}"

# One graph is compiled through both pyCircuit backends before any independent
# reference is admitted into the comparison.
PYC_GATE_RUN_ID="${generated_id}" PYC_CV32E40P_PROGRAM=perf_mix \
PYC_CV32E40P_ITERATIONS="${smoke_iterations}" \
  bash "${PYC_ROOT_DIR}/flows/scripts/run_cv32e40p.sh" \
  >"${out_dir}/generated_build_and_smoke.log" 2>&1

generated_cpp="${generated_dir}/cv32e40p_cpp"
generated_verilator="${generated_dir}/verilator/cv32e40p_verilator"
for path in "${generated_cpp}" "${generated_verilator}"; do
  [[ -x "${path}" ]] || pyc_die "missing generated model ${path}"
done

clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${shared_dir}/tb" -I"${shared_dir}/handwritten" \
  -I"${baseline_dir}/handwritten" \
  "${baseline_dir}/handwritten/tb_handwritten.cpp" -o "${handwritten_exe}"

# Compile the frozen upstream manifest directly.  The warning exceptions are
# narrowly required by CV32E40P v1.8.3 with Verilator 5.020; -Wno-fatal does
# not hide compilation errors and the complete log is retained as evidence.
DESIGN_RTL_DIR="${upstream_dir}/rtl" verilator --cc --exe --build \
  --top-module cv32e40p_official_top \
  -Wno-fatal -Wno-PINMISSING -Wno-BLKANDNBLK -Wno-COMBDLY \
  -O3 -j "${PYC_SIM_JOBS:-8}" --Mdir "${official_build}" \
  -f "${upstream_dir}/cv32e40p_manifest.flist" \
  "${baseline_dir}/official/cv32e40p_official_top.sv" \
  "${baseline_dir}/official/tb_official.cpp" \
  -CFLAGS "-std=c++17 -O2 -I${shared_dir}/tb" \
  -o cv32e40p_official >"${out_dir}/official_build.log" 2>&1
[[ -x "${official_exe}" ]] || pyc_die "official CV32E40P model build failed"

# Exact LC-COMMIT-BUNDLE-V2 equality across both generated backends and the
# independent handwritten state machine, for every directed program.
program_specs=(
  "rv32i_smoke:3:0"
  "rv32m_smoke:3:0"
  "zicsr_smoke:3:0"
  "zicsr_illegal:2:0"
  "zca_smoke:3:0"
  "zca_illegal:2:0"
  "perf_mix:3:${smoke_iterations}"
)
for spec in "${program_specs[@]}"; do
  IFS=: read -r program cause program_iterations <<<"${spec}"
  common=(--image "${program_dir}/${program}.memh"
    --iterations "${program_iterations}" --max-cycles "${max_cycles}"
    --expected-trap-cause "${cause}")
  for model in generated_cpp generated_verilator handwritten_cpp; do
    case "${model}" in
    generated_cpp) exe="${generated_cpp}" ;;
    generated_verilator) exe="${generated_verilator}" ;;
    handwritten_cpp) exe="${handwritten_exe}" ;;
    esac
    "${exe}" "${common[@]}" --trace "${out_dir}/${program}.${model}.jsonl" \
      >"${out_dir}/${program}.${model}.log"
  done
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
    "${out_dir}/${program}.generated_cpp.jsonl" \
    "${out_dir}/${program}.generated_verilator.jsonl" \
    --reference-backend cpp --candidate-backend verilog \
    --summary "${out_dir}/${program}.generated_equivalence.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
    "${out_dir}/${program}.generated_cpp.jsonl" \
    "${out_dir}/${program}.handwritten_cpp.jsonl" \
    --reference-backend cpp --candidate-backend handwritten-cpp \
    --summary "${out_dir}/${program}.handwritten_equivalence.json"
done

for model in generated_cpp generated_verilator handwritten_cpp; do
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_m.py" \
    "${out_dir}/rv32m_smoke.${model}.jsonl" --profile cv32e40p --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_smoke.${model}.jsonl" --profile cv32e40p --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_illegal.${model}.jsonl" --profile cv32e40p \
    --require-illegal-write
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_smoke.${model}.jsonl" --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_illegal.${model}.jsonl" --require-illegal
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_perf.py" \
    "${out_dir}/perf_mix.${model}.jsonl" --profile cv32e40p \
    --iterations "${smoke_iterations}"
done

# The upstream synthesizable RTL has no Verilator-exportable full RVFI.  Its
# passive observation wrapper therefore proves exact retirement control flow,
# canonical compressed expansion, terminal EBREAK, and the same memory
# signature for the common performance image; full WB/memory bundle equality
# remains the three-model gate above.
"${official_exe}" --image "${program_dir}/perf_mix.memh" \
  --iterations "${smoke_iterations}" --max-cycles "${max_cycles}" \
  --expected-trap-cause 3 --trace "${out_dir}/perf_mix.official.jsonl" \
  >"${out_dir}/perf_mix.official.log"
python3 "${PYC_ROOT_DIR}/flows/tools/verify_cv32e40p_official_equivalence.py" \
  "${out_dir}/perf_mix.generated_cpp.jsonl" \
  "${out_dir}/perf_mix.official.jsonl" \
  --official-result-log "${out_dir}/perf_mix.official.log" \
  --iterations "${smoke_iterations}" \
  --summary "${out_dir}/official_equivalence.json"

run_bench() {
  if [[ -n "${bench_cpu}" ]]; then
    taskset -c "${bench_cpu}" "$@"
  else
    "$@"
  fi
}
generated_image="${program_dir}/perf_mix.memh"
for exe in "${generated_cpp}" "${generated_verilator}" "${handwritten_exe}" \
  "${official_exe}"; do
  run_bench "${exe}" --image "${generated_image}" --no-trace \
    --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
done

run_trial() {
  local key="$1" trial="$2" exe
  case "${key}" in
  generated_cpp) exe="${generated_cpp}" ;;
  generated_verilator) exe="${generated_verilator}" ;;
  handwritten_cpp) exe="${handwritten_exe}" ;;
  official_verilator) exe="${official_exe}" ;;
  *) pyc_die "unknown model key ${key}" ;;
  esac
  run_bench "${exe}" --image "${generated_image}" --no-trace \
    --iterations "${iterations}" --max-cycles "${max_cycles}" \
    | tee "${out_dir}/${key}_${trial}.log"
}
models=(generated_cpp generated_verilator handwritten_cpp official_verilator)
for ((trial = 1; trial <= repeats; ++trial)); do
  offset=$(( (trial - 1) % 4 ))
  for ((index = 0; index < 4; ++index)); do
    run_trial "${models[$(( (index + offset) % 4 ))]}" "${trial}"
  done
done

pyc_cycles=$((28 * iterations + 31))
official_cycles=$((12 * iterations + 17))
expected_commits=$((9 * iterations + 12))
python3 "${PYC_ROOT_DIR}/flows/tools/summarize_cpu_performance_matrix.py" \
  --log-dir "${out_dir}" --repeats "${repeats}" \
  --expected-commits "${expected_commits}" --reference generated_cpp \
  --model "generated_cpp:cpp:${pyc_cycles}" \
  --model "generated_verilator:verilog:${pyc_cycles}" \
  --model "handwritten_cpp:handwritten-cpp:${pyc_cycles}" \
  --model "official_verilator:official-cv32e40p-verilator:${official_cycles}" \
  --summary "${out_dir}/performance_summary.json"

{
  echo "upstream_tag=${upstream_tag}"
  echo "upstream_commit=${upstream_commit}"
  echo "upstream_config=COREV_PULP=0,FPU=0,ZFINX=0,NUM_MHPMCOUNTERS=1"
  echo "docker_image=${image}"
  echo "benchmark_cpu=${bench_cpu:-unbound}"
  clang++ --version | sed -n '1p'
  verilator --version
  riscv64-unknown-elf-gcc --version | sed -n '1p'
  lscpu | grep -E 'Model name|Socket\(s\)|Core\(s\)|Thread\(s\)|CPU max MHz'
} >"${out_dir}/environment.txt"
sha256sum "${generated_cpp}" "${generated_verilator}" "${handwritten_exe}" \
  "${official_exe}" "${program_dir}/perf_mix.memh" \
  >"${out_dir}/artifact_sha256.txt"

python3 - "${out_dir}" "${upstream_tag}" "${upstream_commit}" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
summary = {
    "status": "pass",
    "baseline": "cv32e40p",
    "upstream_tag": sys.argv[2],
    "upstream_commit": sys.argv[3],
    "generated_profile": "cv32e40p",
    "commit_schema": "LC-COMMIT-BUNDLE-V2",
    "full_bundle_equivalence": [
        "generated-cpp",
        "generated-verilator",
        "handwritten-cpp",
    ],
    "official_equivalence_scope": (
        "order/pc/length/32-bit-insn/compressed-expansion/trap/signature"
    ),
    "official_equivalence": json.loads(
        (out / "official_equivalence.json").read_text(encoding="utf-8")
    ),
    "performance": json.loads(
        (out / "performance_summary.json").read_text(encoding="utf-8")
    ),
}
(out / "summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(out / "summary.json")
PY

pyc_log "CV32E40P four-model comparison passed: ${out_dir}/summary.json"

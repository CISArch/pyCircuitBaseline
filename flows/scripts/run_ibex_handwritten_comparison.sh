#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

baseline_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"
handwritten_dir="${baseline_dir}/handwritten"
out_root="$(pyc_out_root)/baselines/ibex-handwritten"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-ibex-handwritten}"
out_dir="${out_root}/${run_id}"
build_dir="${out_root}/build"
program_dir="${out_root}/programs"
pyc_run="${PYC_IBEX_HANDWRITTEN_PYC_RUN_DIR:-$(pyc_out_root)/baselines/ibex-small/20260812-ibex-small-final-suite-perf_mix}"
generated_cpp="${pyc_run}/ibex_small_cpp"
generated_verilator="${pyc_run}/verilator/ibex_small_verilator"
handwritten_cpp="${build_dir}/ibex_small_handwritten"
iterations="${PYC_IBEX_HANDWRITTEN_ITERATIONS:-200000}"
repeats="${PYC_IBEX_HANDWRITTEN_REPEATS:-9}"
smoke_iterations="${PYC_IBEX_HANDWRITTEN_SMOKE_ITERATIONS:-64}"
max_cycles="${PYC_IBEX_HANDWRITTEN_MAX_CYCLES:-100000000}"
bench_cpu="${PYC_IBEX_BENCH_CPU:-}"
image="${PYC_IBEX_DOCKER_IMAGE:-pycircuit-llvm19:ssq-20260812}"
host_mode="${PYC_IBEX_HANDWRITTEN_HOST_MODE:-0}"
cxx="${CXX:-clang++}"

(( iterations > 0 )) || pyc_die "PYC_IBEX_HANDWRITTEN_ITERATIONS must be positive"
(( repeats > 0 )) || pyc_die "PYC_IBEX_HANDWRITTEN_REPEATS must be positive"
(( smoke_iterations > 0 )) || pyc_die "PYC_IBEX_HANDWRITTEN_SMOKE_ITERATIONS must be positive"

for executable in bash python3; do
  command -v "${executable}" >/dev/null 2>&1 || pyc_die "missing ${executable}"
done
for artifact in "${generated_cpp}" "${generated_verilator}"; do
  [[ -x "${artifact}" ]] || pyc_die \
    "missing generated comparison artifact ${artifact}; run the Ibex-small suite first"
done

if [[ "${host_mode}" != "1" ]]; then
  command -v docker >/dev/null 2>&1 || pyc_die "missing docker"
  docker_user="$(id -u):$(id -g)"
  run_in_container=(docker run --rm --user "${docker_user}"
    -v "${PYC_ROOT_DIR}:${PYC_ROOT_DIR}" -w "${PYC_ROOT_DIR}" "${image}")
fi

run_model() {
  if [[ "${host_mode}" == "1" ]]; then
    "$@"
  else
    "${run_in_container[@]}" "$@"
  fi
}

if [[ "${host_mode}" == "1" ]]; then
  for executable in riscv64-unknown-elf-gcc riscv64-unknown-elf-objcopy \
    riscv64-unknown-elf-objdump; do
    command -v "${executable}" >/dev/null 2>&1 || pyc_die "missing ${executable}"
  done
fi

mkdir -p "${out_dir}" "${build_dir}" "${program_dir}"
run_model env PYC_IBEX_PROGRAM_OUT="${program_dir}" \
  bash "${baseline_dir}/tools/build_programs.sh" \
  >"${out_dir}/program_build.log"

run_benchmark_model() {
  if [[ -n "${bench_cpu}" ]]; then
    run_model taskset -c "${bench_cpu}" "$@"
  else
    run_model "$@"
  fi
}

pyc_log "building handwritten Ibex-small model with ${cxx} -O2 -DNDEBUG"
run_model "${cxx}" -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${baseline_dir}/tb" -I"${handwritten_dir}" \
  "${handwritten_dir}/tb_handwritten.cpp" -o "${handwritten_cpp}" \
  >"${out_dir}/handwritten_build.log" 2>&1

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
  program_image="${program_dir}/${program}.memh"
  cpp_trace="${out_dir}/${program}.generated-cpp.jsonl"
  verilator_trace="${out_dir}/${program}.generated-verilator.jsonl"
  handwritten_trace="${out_dir}/${program}.handwritten-cpp.jsonl"

  pyc_log "checking handwritten cycle equality: ${program}"
  run_model "${generated_cpp}" --image "${program_image}" --trace "${cpp_trace}" \
    --iterations "${program_iterations}" --max-cycles "${max_cycles}" \
    --expected-trap-cause "${cause}" \
    | tee "${out_dir}/${program}.generated-cpp.log"
  run_model "${generated_verilator}" --image "${program_image}" \
    --trace "${verilator_trace}" --iterations "${program_iterations}" \
    --max-cycles "${max_cycles}" --expected-trap-cause "${cause}" \
    | tee "${out_dir}/${program}.generated-verilator.log"
  run_model "${handwritten_cpp}" --image "${program_image}" \
    --trace "${handwritten_trace}" --iterations "${program_iterations}" \
    --max-cycles "${max_cycles}" --expected-trap-cause "${cause}" \
    | tee "${out_dir}/${program}.handwritten-cpp.log"

  python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
    "${cpp_trace}" "${verilator_trace}" \
    --reference-backend cpp --candidate-backend verilog \
    --dump-dir "${out_dir}/dfx/${program}/generated-verilator" \
    --summary "${out_dir}/${program}.generated-equivalence.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
    "${cpp_trace}" "${handwritten_trace}" \
    --reference-backend cpp --candidate-backend handwritten-cpp \
    --dump-dir "${out_dir}/dfx/${program}/handwritten-cpp" \
    --summary "${out_dir}/${program}.handwritten-equivalence.json"
done

for backend in generated-cpp generated-verilator handwritten-cpp; do
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_m.py" \
    "${out_dir}/rv32m_smoke.${backend}.jsonl" --require-complete \
    --summary "${out_dir}/rv32m_smoke.${backend}.summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_smoke.${backend}.jsonl" --require-complete \
    --summary "${out_dir}/zicsr_smoke.${backend}.summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_illegal.${backend}.jsonl" --require-illegal-write \
    --summary "${out_dir}/zicsr_illegal.${backend}.summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_smoke.${backend}.jsonl" --require-complete \
    --summary "${out_dir}/zca_smoke.${backend}.summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_illegal.${backend}.jsonl" --require-illegal \
    --summary "${out_dir}/zca_illegal.${backend}.summary.json"
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_perf.py" \
    "${out_dir}/perf_mix.${backend}.jsonl" --iterations "${smoke_iterations}" \
    --summary "${out_dir}/perf_mix.${backend}.summary.json"
done

perf_image="${program_dir}/perf_mix.memh"
run_benchmark_model "${generated_cpp}" --image "${perf_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
run_benchmark_model "${generated_verilator}" --image "${perf_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
run_benchmark_model "${handwritten_cpp}" --image "${perf_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null

run_generated_cpp_trial() {
  local trial="$1"
  run_benchmark_model "${generated_cpp}" --image "${perf_image}" --no-trace \
    --iterations "${iterations}" --max-cycles "${max_cycles}" \
    | tee "${out_dir}/generated_cpp_${trial}.log"
}

run_generated_verilator_trial() {
  local trial="$1"
  run_benchmark_model "${generated_verilator}" --image "${perf_image}" \
    --no-trace --iterations "${iterations}" --max-cycles "${max_cycles}" \
    | tee "${out_dir}/generated_verilator_${trial}.log"
}

run_handwritten_cpp_trial() {
  local trial="$1"
  run_benchmark_model "${handwritten_cpp}" --image "${perf_image}" --no-trace \
    --iterations "${iterations}" --max-cycles "${max_cycles}" \
    | tee "${out_dir}/handwritten_cpp_${trial}.log"
}

for ((trial = 1; trial <= repeats; ++trial)); do
  case $((trial % 3)) in
  1)
    run_generated_cpp_trial "${trial}"
    run_generated_verilator_trial "${trial}"
    run_handwritten_cpp_trial "${trial}"
    ;;
  2)
    run_generated_verilator_trial "${trial}"
    run_handwritten_cpp_trial "${trial}"
    run_generated_cpp_trial "${trial}"
    ;;
  0)
    run_handwritten_cpp_trial "${trial}"
    run_generated_cpp_trial "${trial}"
    run_generated_verilator_trial "${trial}"
    ;;
  esac
done

python3 "${PYC_ROOT_DIR}/flows/tools/summarize_ibex_handwritten_performance.py" \
  --log-dir "${out_dir}" --iterations "${iterations}" --repeats "${repeats}" \
  --summary "${out_dir}/performance_summary.json"

{
  echo "host_uname=$(uname -a)"
  echo "benchmark_cpu=${bench_cpu:-unbound}"
  echo "compiler_flags=-std=c++17 -O2 -DNDEBUG"
  echo "riscv_gcc=$(run_model riscv64-unknown-elf-gcc --version | sed -n '1p')"
  if command -v docker >/dev/null 2>&1; then
    echo "docker_image=${image}"
    echo "docker_image_id=$(docker image inspect "${image}" --format '{{.Id}}' 2>/dev/null || true)"
  fi
  run_model "${cxx}" --version | sed -n '1p'
  run_model verilator --version
  run_model sh -c \
    "lscpu | grep -E 'Model name|Socket\\(s\\)|Core\\(s\\)|Thread\\(s\\)|CPU max MHz'"
} >"${out_dir}/environment.txt"

sha256sum "${generated_cpp}" "${generated_verilator}" "${handwritten_cpp}" \
  >"${out_dir}/executable_sha256.txt"
wc -l "${handwritten_dir}/ibex_small_handwritten.hpp" \
  "${handwritten_dir}/tb_handwritten.cpp" >"${out_dir}/handwritten_loc.txt"

python3 - "${out_dir}" "${image}" "${bench_cpu}" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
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
    "model": "handwritten-cycle-exact-ibex-small",
    "commit_schema": "LC-COMMIT-BUNDLE-V2",
    "docker_image": sys.argv[2],
    "cpu_affinity": sys.argv[3] or None,
    "equivalence": {
        program: json.loads(
            (out / f"{program}.handwritten-equivalence.json").read_text(
                encoding="utf-8"
            )
        )
        for program in programs
    },
    "performance": json.loads(
        (out / "performance_summary.json").read_text(encoding="utf-8")
    ),
}
(out / "summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(out / "summary.json")
PY

pyc_log "handwritten Ibex comparison passed: ${out_dir}/summary.json"

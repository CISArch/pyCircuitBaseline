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
    -e PYC_IBEX_MAXPERF_COMPARE_ITERATIONS="${PYC_IBEX_MAXPERF_COMPARE_ITERATIONS:-20000}" \
    -e PYC_IBEX_MAXPERF_COMPARE_REPEATS="${PYC_IBEX_MAXPERF_COMPARE_REPEATS:-5}" \
    -e PYC_IBEX_MAXPERF_SMOKE_ITERATIONS="${PYC_IBEX_MAXPERF_SMOKE_ITERATIONS:-64}" \
    -e PYC_IBEX_BENCH_CPU="${PYC_IBEX_BENCH_CPU:-}" \
    -e PYC_SIM_JOBS="${PYC_SIM_JOBS:-8}" \
    "${image}" bash "$0"
  exit $?
fi

pyc_find_pycc
baseline_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_maxperf"
shared_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"
upstream_dir="${PYC_IBEX_OFFICIAL_DIR:-${PYC_ROOT_DIR}/temp/ibex-official}"
upstream_commit="7b5df75a041affe56e8c235260f98a09b3319008"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-ibex-maxperf-comparison}"
out_root="$(pyc_out_root)/baselines/ibex-maxperf-comparison"
out_dir="${out_root}/${run_id}"
generated_id="${run_id}-generated"
generated_dir="$(pyc_out_root)/baselines/ibex-maxperf/${generated_id}"
program_dir="$(pyc_out_root)/ibex-maxperf/programs"
handwritten_exe="${out_dir}/ibex_maxperf_handwritten"
official_build="${out_root}/official-build"
official_exe="${official_build}/Vibex_official_maxperf_top"
official_program_dir="${out_dir}/official-program"
iterations="${PYC_IBEX_MAXPERF_COMPARE_ITERATIONS:-20000}"
repeats="${PYC_IBEX_MAXPERF_COMPARE_REPEATS:-5}"
smoke_iterations="${PYC_IBEX_MAXPERF_SMOKE_ITERATIONS:-64}"
max_cycles="${PYC_IBEX_MAXPERF_MAX_CYCLES:-100000000}"
bench_cpu="${PYC_IBEX_BENCH_CPU:-}"

(( iterations > 0 && repeats > 0 && smoke_iterations > 0 )) || \
  pyc_die "iterations, repeats, and smoke iterations must be positive"
[[ "$(git -C "${upstream_dir}" rev-parse HEAD)" == "${upstream_commit}" ]] || \
  pyc_die "official Ibex checkout must be pinned at ${upstream_commit}"
mkdir -p "${out_dir}" "${official_program_dir}"

PYC_GATE_RUN_ID="${generated_id}" PYC_IBEX_MAXPERF_PROGRAM=perf_mix \
PYC_IBEX_MAXPERF_ITERATIONS="${smoke_iterations}" \
  bash "${PYC_ROOT_DIR}/flows/scripts/run_ibex_maxperf.sh" \
  >"${out_dir}/generated_build_and_smoke.log" 2>&1

generated_cpp="${generated_dir}/ibex_maxperf_cpp"
generated_verilator="${generated_dir}/verilator/ibex_maxperf_verilator"
for path in "${generated_cpp}" "${generated_verilator}"; do
  [[ -x "${path}" ]] || pyc_die "missing generated model ${path}"
done

clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${shared_dir}/tb" -I"${shared_dir}/handwritten" \
  -I"${baseline_dir}/handwritten" \
  "${baseline_dir}/handwritten/tb_handwritten.cpp" -o "${handwritten_exe}"

fusesoc_venv="$(pyc_out_root)/baselines/ibex-official/venv"
fusesoc_script="${fusesoc_venv}/bin/fusesoc"
fusesoc_site="$(find "${fusesoc_venv}/lib" -maxdepth 2 -type d \
  -name site-packages -print -quit 2>/dev/null || true)"
[[ -f "${fusesoc_script}" && -n "${fusesoc_site}" ]] || pyc_die \
  "missing isolated FuseSoC environment; run run_ibex_official_comparison.sh once"
PYTHONPATH="${fusesoc_site}" XDG_CACHE_HOME="${out_root}/xdg-cache" \
XDG_CONFIG_HOME="${out_root}/xdg-config" python3 "${fusesoc_script}" \
  --cores-root="${upstream_dir}" \
  --cores-root="${baseline_dir}/official" run --target=sim --setup --build \
  --work-root="${official_build}" pycircuit:baseline:ibex_official_maxperf \
  --make_options="-j${PYC_SIM_JOBS:-8}" >"${out_dir}/official_build.log" 2>&1
[[ -x "${official_exe}" ]] || pyc_die "official maxperf model build failed"

riscv64-unknown-elf-gcc -march=rv32imc -mabi=ilp32 -mcmodel=medany \
  -nostdlib -nostartfiles -static -Wl,--build-id=none -Wl,--no-relax \
  -Wl,-T,"${shared_dir}/official/link.ld" "${shared_dir}/programs/perf_mix.S" \
  -o "${official_program_dir}/perf_mix.elf"
riscv64-unknown-elf-objcopy -O binary \
  "${official_program_dir}/perf_mix.elf" "${official_program_dir}/perf_mix.bin"
python3 "${shared_dir}/tools/bin_to_memh.py" \
  "${official_program_dir}/perf_mix.bin" "${official_program_dir}/perf_mix.memh"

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
  common=(--image "${program_dir}/${program}.memh" --iterations "${program_iterations}"
    --max-cycles "${max_cycles}" --expected-trap-cause "${cause}")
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
    "${out_dir}/rv32m_smoke.${model}.jsonl" --profile maxperf --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_smoke.${model}.jsonl" --profile maxperf --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_csr.py" \
    "${out_dir}/zicsr_illegal.${model}.jsonl" --profile maxperf --require-illegal-write
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_smoke.${model}.jsonl" --require-complete
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_zca.py" \
    "${out_dir}/zca_illegal.${model}.jsonl" --require-illegal
  python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_perf.py" \
    "${out_dir}/perf_mix.${model}.jsonl" --profile maxperf \
    --iterations "${smoke_iterations}"
done

"${official_exe}" --image "${official_program_dir}/perf_mix.memh" \
  --iterations "${smoke_iterations}" --trace "${out_dir}/perf_mix.official.jsonl" \
  --max-cycles "${max_cycles}" >"${out_dir}/perf_mix.official.log"
python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_official_equivalence.py" \
  "${out_dir}/perf_mix.generated_cpp.jsonl" "${out_dir}/perf_mix.official.jsonl" \
  --iterations "${smoke_iterations}" --profile maxperf \
  --summary "${out_dir}/official_equivalence.json"

run_bench() {
  if [[ -n "${bench_cpu}" ]]; then
    taskset -c "${bench_cpu}" "$@"
  else
    "$@"
  fi
}
generated_image="${program_dir}/perf_mix.memh"
official_image="${official_program_dir}/perf_mix.memh"
run_bench "${generated_cpp}" --image "${generated_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
run_bench "${generated_verilator}" --image "${generated_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
run_bench "${handwritten_exe}" --image "${generated_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null
run_bench "${official_exe}" --image "${official_image}" --no-trace \
  --iterations "${iterations}" --max-cycles "${max_cycles}" >/dev/null

run_trial() {
  local key="$1" trial="$2" exe image_path
  case "${key}" in
  generated_cpp) exe="${generated_cpp}"; image_path="${generated_image}" ;;
  generated_verilator) exe="${generated_verilator}"; image_path="${generated_image}" ;;
  handwritten_cpp) exe="${handwritten_exe}"; image_path="${generated_image}" ;;
  official_verilator) exe="${official_exe}"; image_path="${official_image}" ;;
  esac
  run_bench "${exe}" --image "${image_path}" --no-trace \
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

pyc_cycles=$((28 * iterations + 30))
official_cycles=$((11 * iterations + 18))
expected_commits=$((9 * iterations + 12))
python3 "${PYC_ROOT_DIR}/flows/tools/summarize_cpu_performance_matrix.py" \
  --log-dir "${out_dir}" --repeats "${repeats}" \
  --expected-commits "${expected_commits}" --reference generated_cpp \
  --model "generated_cpp:cpp:${pyc_cycles}" \
  --model "generated_verilator:verilog:${pyc_cycles}" \
  --model "handwritten_cpp:handwritten-cpp:${pyc_cycles}" \
  --model "official_verilator:official-ibex-maxperf-verilator:${official_cycles}" \
  --summary "${out_dir}/performance_summary.json"

{
  echo "upstream_commit=${upstream_commit}"
  echo "upstream_config=maxperf"
  echo "docker_image=${image}"
  echo "benchmark_cpu=${bench_cpu:-unbound}"
  clang++ --version | sed -n '1p'
  verilator --version
  riscv64-unknown-elf-gcc --version | sed -n '1p'
  lscpu | grep -E 'Model name|Socket\(s\)|Core\(s\)|Thread\(s\)|CPU max MHz'
} >"${out_dir}/environment.txt"
sha256sum "${generated_cpp}" "${generated_verilator}" "${handwritten_exe}" \
  "${official_exe}" >"${out_dir}/executable_sha256.txt"

python3 - "${out_dir}" "${upstream_commit}" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
summary = {
    "status": "pass",
    "baseline": "ibex-maxperf",
    "upstream_commit": sys.argv[2],
    "upstream_config": "maxperf",
    "commit_schema": "LC-COMMIT-BUNDLE-V2",
    "official_equivalence": json.loads((out / "official_equivalence.json").read_text()),
    "performance": json.loads((out / "performance_summary.json").read_text()),
}
(out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
print(out / "summary.json")
PY

pyc_log "Ibex-maxperf four-model comparison passed: ${out_dir}/summary.json"

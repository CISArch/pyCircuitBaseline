#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

image="${PYC_C_MODEL_PROFILE_IMAGE:-pycircuit-llvm19:ssq-20260812}"
profile_cpu="${PYC_C_MODEL_PROFILE_CPU:-18}"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-c-model-profile}"
out_dir="$(pyc_out_root)/perf/c-model-gap/${run_id}"
profile_cache="${PYC_C_MODEL_PROFILE_CACHE:-1}"
profile_hotspots="${PYC_C_MODEL_PROFILE_HOTSPOTS:-1}"
hotspot_seconds="${PYC_C_MODEL_PROFILE_HOTSPOT_SECONDS:-6}"

rf_generated_cycles="${PYC_C_MODEL_PROFILE_RF_GENERATED_CYCLES:-500000}"
rf_handwritten_cycles="${PYC_C_MODEL_PROFILE_RF_HANDWRITTEN_CYCLES:-50000000}"
cpu_generated_iterations="${PYC_C_MODEL_PROFILE_CPU_GENERATED_ITERATIONS:-100000}"
cpu_handwritten_iterations="${PYC_C_MODEL_PROFILE_CPU_HANDWRITTEN_ITERATIONS:-1000000}"

rf_dir="${PYC_C_MODEL_PROFILE_RF_DIR:-$(pyc_out_root)/perf/native-regfile/20260813-native-regfile-final}"
small_dir="${PYC_C_MODEL_PROFILE_SMALL_DIR:-$(pyc_out_root)/baselines/ibex-small/20260813-ibex-small-after-cv32-perf_mix}"
maxperf_dir="${PYC_C_MODEL_PROFILE_MAXPERF_DIR:-$(pyc_out_root)/baselines/ibex-maxperf/20260813-ibex-maxperf-after-cv32-generated}"
cv32_dir="${PYC_C_MODEL_PROFILE_CV32_DIR:-$(pyc_out_root)/baselines/cv32e40p/20260813-cv32e40p-final-r2-generated}"

rf_exe="${rf_dir}/regfile_perf_bench"
small_generated="${small_dir}/ibex_small_cpp"
maxperf_generated="${maxperf_dir}/ibex_maxperf_cpp"
cv32_generated="${cv32_dir}/cv32e40p_cpp"
small_image="$(pyc_out_root)/ibex-small/programs/perf_mix.memh"
maxperf_image="$(pyc_out_root)/ibex-maxperf/programs/perf_mix.memh"
cv32_image="$(pyc_out_root)/cv32e40p/programs/perf_mix.memh"

for value in "${profile_cpu}" "${hotspot_seconds}" "${rf_generated_cycles}" \
  "${rf_handwritten_cycles}" "${cpu_generated_iterations}" \
  "${cpu_handwritten_iterations}"; do
  [[ "${value}" =~ ^[1-9][0-9]*$ ]] || pyc_die \
    "profile CPU, durations, cycles, and iterations must be positive integers"
done
for flag in "${profile_cache}" "${profile_hotspots}"; do
  [[ "${flag}" == "0" || "${flag}" == "1" ]] || pyc_die \
    "PYC_C_MODEL_PROFILE_CACHE/HOTSPOTS must be 0 or 1"
done

command -v docker >/dev/null 2>&1 || pyc_die "missing docker"
command -v perf >/dev/null 2>&1 || pyc_die "missing host perf"
command -v jq >/dev/null 2>&1 || pyc_die "missing jq"
[[ -d "/sys/devices/system/cpu/cpu${profile_cpu}" ]] || pyc_die \
  "profile CPU ${profile_cpu} is not online"
if [[ -r /proc/sys/kernel/perf_event_paranoid ]]; then
  perf_paranoid="$(</proc/sys/kernel/perf_event_paranoid)"
  (( perf_paranoid <= 2 )) || pyc_die \
    "perf_event_paranoid=${perf_paranoid}; user-space profiling requires <= 2"
fi
[[ ! -e "${out_dir}" ]] || pyc_die "output directory already exists: ${out_dir}"
mkdir -p "${out_dir}/equivalence"

required_artifacts=(
  "${rf_exe}"
  "${rf_dir}/structural_counts.json"
  "${small_generated}"
  "${small_dir}/cpp_compile_profile.json"
  "${maxperf_generated}"
  "${maxperf_dir}/cpp_compile_profile.json"
  "${cv32_generated}"
  "${cv32_dir}/cpp_compile_profile.json"
  "${small_image}"
  "${maxperf_image}"
  "${cv32_image}"
)
for path in "${required_artifacts[@]}"; do
  [[ -r "${path}" ]] || pyc_die \
    "missing prerequisite ${path}; reproduce the corresponding baseline first"
done
for path in "${rf_exe}" "${small_generated}" "${maxperf_generated}" \
  "${cv32_generated}"; do
  [[ -x "${path}" ]] || pyc_die "profile target is not executable: ${path}"
done

run_in_image() {
  docker run --rm --user "$(id -u):$(id -g)" \
    --cpuset-cpus "${profile_cpu}" \
    -v "${PYC_ROOT_DIR}:${PYC_ROOT_DIR}" -w "${PYC_ROOT_DIR}" \
    "${image}" "$@"
}

small_handwritten="${out_dir}/ibex_small_handwritten"
maxperf_handwritten="${out_dir}/ibex_maxperf_handwritten"
cv32_handwritten="${out_dir}/cv32e40p_handwritten"
shared_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small"

pyc_log "building current handwritten controls"
run_in_image clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${shared_dir}/tb" -I"${shared_dir}/handwritten" \
  "${shared_dir}/handwritten/tb_handwritten.cpp" -o "${small_handwritten}"
run_in_image clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${shared_dir}/tb" -I"${shared_dir}/handwritten" \
  -I"${PYC_ROOT_DIR}/designs/baselines/ibex_maxperf/handwritten" \
  "${PYC_ROOT_DIR}/designs/baselines/ibex_maxperf/handwritten/tb_handwritten.cpp" \
  -o "${maxperf_handwritten}"
run_in_image clang++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Werror \
  -I"${shared_dir}/tb" -I"${shared_dir}/handwritten" \
  -I"${PYC_ROOT_DIR}/designs/baselines/cv32e40p/handwritten" \
  "${PYC_ROOT_DIR}/designs/baselines/cv32e40p/handwritten/tb_handwritten.cpp" \
  -o "${cv32_handwritten}"

pyc_log "checking behavior before profiling"
run_in_image "${rf_exe}" --model verify --verify-cycles 8192 \
  --stimulus-period 4096 >"${out_dir}/equivalence/native_regfile.log"
grep -q '^VERIFY status=pass ' "${out_dir}/equivalence/native_regfile.log"

verify_cpu_pair() {
  local key="$1" generated="$2" handwritten="$3" image_path="$4"
  local generated_trace="${out_dir}/equivalence/${key}.generated.jsonl"
  local handwritten_trace="${out_dir}/equivalence/${key}.handwritten.jsonl"
  run_in_image "${generated}" --image "${image_path}" --iterations 64 \
    --max-cycles 1000000 --expected-trap-cause 3 \
    --trace "${generated_trace}" >"${out_dir}/equivalence/${key}.generated.log"
  run_in_image "${handwritten}" --image "${image_path}" --iterations 64 \
    --max-cycles 1000000 --expected-trap-cause 3 \
    --trace "${handwritten_trace}" >"${out_dir}/equivalence/${key}.handwritten.log"
  run_in_image python3 "${PYC_ROOT_DIR}/flows/tools/verify_cpu_equivalence.py" \
    "${generated_trace}" "${handwritten_trace}" \
    --reference-backend cpp --candidate-backend handwritten-cpp \
    --summary "${out_dir}/equivalence/${key}.summary.json"
}

verify_cpu_pair ibex_small "${small_generated}" "${small_handwritten}" \
  "${small_image}"
verify_cpu_pair ibex_maxperf "${maxperf_generated}" "${maxperf_handwritten}" \
  "${maxperf_image}"
verify_cpu_pair cv32e40p "${cv32_generated}" "${cv32_handwritten}" \
  "${cv32_image}"

active_container=""
profile_sequence=0
cleanup_container() {
  if [[ -n "${active_container}" ]] && \
    docker inspect "${active_container}" >/dev/null 2>&1; then
    docker rm -f "${active_container}" >/dev/null 2>&1 || true
  fi
  active_container=""
}
trap cleanup_container EXIT INT TERM

start_profile_container() {
  local key="$1"
  shift
  profile_sequence=$((profile_sequence + 1))
  active_container="pyc-cmodel-${profile_sequence}-$$"
  docker run -d --name "${active_container}" --user "$(id -u):$(id -g)" \
    --cpuset-cpus "${profile_cpu}" \
    -v "${PYC_ROOT_DIR}:${PYC_ROOT_DIR}" -w "${PYC_ROOT_DIR}" \
    "${image}" bash -c 'sleep 1; exec "$@"' bash "$@" \
    >"${out_dir}/${key}.container_id"
}

finish_profile_container() {
  local key="$1" exit_code
  exit_code="$(docker wait "${active_container}")"
  echo "${exit_code}" >"${out_dir}/${key}.exit_code"
  docker logs "${active_container}" >"${out_dir}/${key}.result.log" 2>&1
  docker rm "${active_container}" >/dev/null
  active_container=""
  [[ "${exit_code}" == "0" ]] || pyc_die \
    "profile target ${key} exited with ${exit_code}"
}

profile_stat() {
  local key="$1"
  shift
  start_profile_container "${key}" "$@"
  local profile_pid
  profile_pid="$(docker inspect -f '{{.State.Pid}}' "${active_container}")"
  LC_ALL=C perf stat -x ';' -o "${out_dir}/${key}.perf.csv" \
    -e task-clock:u,cycles:u,instructions:u,branches:u,branch-misses:u \
    -p "${profile_pid}"
  finish_profile_container "${key}"
}

profile_cache_stat() {
  local key="$1"
  shift
  start_profile_container "${key}.cache" "$@"
  local profile_pid
  profile_pid="$(docker inspect -f '{{.State.Pid}}' "${active_container}")"
  LC_ALL=C perf stat -x ';' -o "${out_dir}/${key}.cache.perf.csv" \
    -e L1-dcache-loads:u,L1-dcache-load-misses:u,L1-icache-load-misses:u,LLC-loads:u,LLC-load-misses:u,iTLB-load-misses:u \
    -p "${profile_pid}"
  finish_profile_container "${key}.cache"
}

profile_hotspot() {
  local key="$1"
  shift
  start_profile_container "${key}_hotspot" "$@"
  local profile_pid
  profile_pid="$(docker inspect -f '{{.State.Pid}}' "${active_container}")"
  perf record -q -F 997 -e cycles:u -p "${profile_pid}" \
    -o "${out_dir}/${key}_hotspot.perf.data" -- sleep "${hotspot_seconds}"
  perf report --stdio --no-children --percent-limit 0.1 \
    -i "${out_dir}/${key}_hotspot.perf.data" \
    >"${out_dir}/${key}_hotspot.report.txt"
  finish_profile_container "${key}_hotspot"
}

declare -a rf_generated_command=(
  "${rf_exe}" --model generated --cycles "${rf_generated_cycles}"
  --warmup-cycles 0 --stimulus-period 4096
)
declare -a rf_handwritten_command=(
  "${rf_exe}" --model handwritten --cycles "${rf_handwritten_cycles}"
  --warmup-cycles 0 --stimulus-period 4096
)
declare -a small_generated_command=(
  "${small_generated}" --image "${small_image}" --no-trace
  --iterations "${cpu_generated_iterations}" --max-cycles 100000000
)
declare -a small_handwritten_command=(
  "${small_handwritten}" --image "${small_image}" --no-trace
  --iterations "${cpu_handwritten_iterations}" --max-cycles 100000000
)
declare -a maxperf_generated_command=(
  "${maxperf_generated}" --image "${maxperf_image}" --no-trace
  --iterations "${cpu_generated_iterations}" --max-cycles 100000000
)
declare -a maxperf_handwritten_command=(
  "${maxperf_handwritten}" --image "${maxperf_image}" --no-trace
  --iterations "${cpu_handwritten_iterations}" --max-cycles 100000000
)
declare -a cv32_generated_command=(
  "${cv32_generated}" --image "${cv32_image}" --no-trace
  --iterations "${cpu_generated_iterations}" --max-cycles 100000000
)
declare -a cv32_handwritten_command=(
  "${cv32_handwritten}" --image "${cv32_image}" --no-trace
  --iterations "${cpu_handwritten_iterations}" --max-cycles 100000000
)

pyc_log "collecting non-multiplexed core counters on CPU ${profile_cpu}"
profile_stat rf_generated "${rf_generated_command[@]}"
profile_stat rf_handwritten "${rf_handwritten_command[@]}"
profile_stat ibex_small_generated "${small_generated_command[@]}"
profile_stat ibex_small_handwritten "${small_handwritten_command[@]}"
profile_stat ibex_maxperf_generated "${maxperf_generated_command[@]}"
profile_stat ibex_maxperf_handwritten "${maxperf_handwritten_command[@]}"
profile_stat cv32e40p_generated "${cv32_generated_command[@]}"
profile_stat cv32e40p_handwritten "${cv32_handwritten_command[@]}"

if [[ "${profile_cache}" == "1" ]]; then
  pyc_log "collecting cache/TLB counters"
  profile_cache_stat rf_generated "${rf_generated_command[@]}"
  profile_cache_stat rf_handwritten "${rf_handwritten_command[@]}"
  profile_cache_stat ibex_small_generated "${small_generated_command[@]}"
  profile_cache_stat ibex_small_handwritten "${small_handwritten_command[@]}"
  profile_cache_stat ibex_maxperf_generated "${maxperf_generated_command[@]}"
  profile_cache_stat ibex_maxperf_handwritten "${maxperf_handwritten_command[@]}"
  profile_cache_stat cv32e40p_generated "${cv32_generated_command[@]}"
  profile_cache_stat cv32e40p_handwritten "${cv32_handwritten_command[@]}"
fi

if [[ "${profile_hotspots}" == "1" ]]; then
  pyc_log "sampling generated-model symbols"
  profile_hotspot rf_generated "${rf_generated_command[@]}"
  profile_hotspot ibex_small_generated "${small_generated_command[@]}"
  profile_hotspot ibex_maxperf_generated "${maxperf_generated_command[@]}"
  profile_hotspot cv32e40p_generated "${cv32_generated_command[@]}"
fi

python3 "${PYC_ROOT_DIR}/flows/tools/summarize_c_model_profile.py" \
  --profile-dir "${out_dir}" \
  --sample rf_generated:model:generated \
  --sample rf_handwritten:model:handwritten \
  --sample ibex_small_generated:backend:cpp \
  --sample ibex_small_handwritten:backend:handwritten-cpp \
  --sample ibex_maxperf_generated:backend:cpp \
  --sample ibex_maxperf_handwritten:backend:handwritten-cpp \
  --sample cv32e40p_generated:backend:cpp \
  --sample cv32e40p_handwritten:backend:handwritten-cpp \
  --pair native_regfile:rf_generated:rf_handwritten \
  --pair ibex_small:ibex_small_generated:ibex_small_handwritten \
  --pair ibex_maxperf:ibex_maxperf_generated:ibex_maxperf_handwritten \
  --pair cv32e40p:cv32e40p_generated:cv32e40p_handwritten \
  --summary "${out_dir}/profile_summary.json"

{
  echo "git_commit=$(git -C "${PYC_ROOT_DIR}" rev-parse HEAD)"
  echo "docker_image=${image}"
  echo "profile_cpu=${profile_cpu}"
  echo "perf_event_paranoid=${perf_paranoid:-unknown}"
  perf --version
  docker --version
  lscpu | grep -E 'Model name|Socket\(s\)|Core\(s\)|Thread\(s\)|CPU max MHz'
} >"${out_dir}/environment.txt"
sha256sum "${rf_exe}" "${small_generated}" "${small_handwritten}" \
  "${maxperf_generated}" "${maxperf_handwritten}" "${cv32_generated}" \
  "${cv32_handwritten}" "${small_image}" "${maxperf_image}" "${cv32_image}" \
  "${rf_dir}/structural_counts.json" "${small_dir}/cpp_compile_profile.json" \
  "${maxperf_dir}/cpp_compile_profile.json" \
  "${cv32_dir}/cpp_compile_profile.json" >"${out_dir}/artifact_sha256.txt"

pyc_log "C-model profile PASS: ${out_dir}/profile_summary.json"

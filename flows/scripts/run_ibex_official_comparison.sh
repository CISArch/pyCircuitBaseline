#!/usr/bin/env bash
set -euo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

upstream_commit="7b5df75a041affe56e8c235260f98a09b3319008"
upstream_url="https://github.com/lowRISC/ibex.git"
upstream_dir="${PYC_IBEX_OFFICIAL_DIR:-${PYC_ROOT_DIR}/temp/ibex-official}"
official_dir="${PYC_ROOT_DIR}/designs/baselines/ibex_small/official"
program_source="${PYC_ROOT_DIR}/designs/baselines/ibex_small/programs/perf_mix.S"
program_tool="${PYC_ROOT_DIR}/designs/baselines/ibex_small/tools/bin_to_memh.py"
out_root="$(pyc_out_root)/baselines/ibex-official"
run_id="${PYC_GATE_RUN_ID:-$(date +%Y%m%d-%H%M%S)-ibex-official}"
out_dir="${out_root}/${run_id}"
build_dir="${out_root}/build-small"
venv_dir="${out_root}/venv"
xdg_cache="${out_root}/xdg-cache"
xdg_config="${out_root}/xdg-config"
program_dir="${out_dir}/program"
pyc_run="${PYC_IBEX_PYC_RUN_DIR:-$(pyc_out_root)/baselines/ibex-small/20260812-ibex-small-final-suite-perf_mix}"
pyc_program_dir="${PYC_IBEX_PYC_PROGRAM_DIR:-$(pyc_out_root)/ibex-small/programs}"
pyc_trace="${PYC_IBEX_PYC_TRACE:-${pyc_run}/perf_mix.verilog.jsonl}"
iterations="${PYC_IBEX_OFFICIAL_ITERATIONS:-20000}"
repeats="${PYC_IBEX_OFFICIAL_REPEATS:-5}"
smoke_iterations="${PYC_IBEX_OFFICIAL_SMOKE_ITERATIONS:-64}"
jobs="${PYC_SIM_JOBS:-8}"
image="${PYC_IBEX_DOCKER_IMAGE:-pycircuit-llvm19:ssq-20260812}"
host_mode="${PYC_IBEX_OFFICIAL_HOST_MODE:-0}"
bench_cpu="${PYC_IBEX_BENCH_CPU:-}"

(( iterations > 0 )) || pyc_die "PYC_IBEX_OFFICIAL_ITERATIONS must be positive"
(( repeats > 0 )) || pyc_die "PYC_IBEX_OFFICIAL_REPEATS must be positive"
(( smoke_iterations > 0 )) || pyc_die "PYC_IBEX_OFFICIAL_SMOKE_ITERATIONS must be positive"

for executable in git python3 riscv64-unknown-elf-gcc riscv64-unknown-elf-objcopy; do
  command -v "${executable}" >/dev/null 2>&1 || pyc_die "missing ${executable}"
done

mkdir -p "$(dirname "${upstream_dir}")" "${out_dir}" "${program_dir}" \
  "${xdg_cache}" "${xdg_config}"

if [[ ! -d "${upstream_dir}/.git" ]]; then
  pyc_log "cloning official Ibex into ${upstream_dir}"
  git clone --filter=blob:none --no-checkout "${upstream_url}" "${upstream_dir}"
fi

current_commit="$(git -C "${upstream_dir}" rev-parse HEAD 2>/dev/null || true)"
if [[ "${current_commit}" != "${upstream_commit}" ]]; then
  pyc_log "fetching official Ibex commit ${upstream_commit}"
  git -C "${upstream_dir}" fetch --depth=1 origin "${upstream_commit}"
  git -C "${upstream_dir}" checkout --detach "${upstream_commit}"
fi
[[ "$(git -C "${upstream_dir}" rev-parse HEAD)" == "${upstream_commit}" ]] || \
  pyc_die "official Ibex checkout is not at ${upstream_commit}"

if [[ ! -x "${venv_dir}/bin/python" ]]; then
  pyc_log "creating isolated official-Ibex FuseSoC environment"
  python3 -m venv "${venv_dir}"
  "${venv_dir}/bin/python" -m pip install \
    "fusesoc==2.4.3" pyyaml packaging
fi
fusesoc="${venv_dir}/bin/fusesoc"
venv_site_packages="$(find "${venv_dir}/lib" -maxdepth 2 -type d \
  -name site-packages -print -quit)"
[[ -n "${venv_site_packages}" ]] || pyc_die "missing virtualenv site-packages"

cc="${RISCV_GCC:-riscv64-unknown-elf-gcc}"
objcopy="${RISCV_OBJCOPY:-riscv64-unknown-elf-objcopy}"
elf="${program_dir}/perf_mix.elf"
binary="${program_dir}/perf_mix.bin"
memh="${program_dir}/perf_mix.memh"
"${cc}" -march=rv32imc -mabi=ilp32 -mcmodel=medany \
  -nostdlib -nostartfiles -static -Wl,--build-id=none -Wl,--no-relax \
  -Wl,-T,"${official_dir}/link.ld" "${program_source}" -o "${elf}"
"${objcopy}" -O binary "${elf}" "${binary}"
python3 "${program_tool}" "${binary}" "${memh}"

if [[ "${host_mode}" != "1" ]]; then
  command -v docker >/dev/null 2>&1 || pyc_die "missing docker"
  docker_user="$(id -u):$(id -g)"
  container_root="${PYC_ROOT_DIR}"
  run_in_container=(docker run --rm --user "${docker_user}"
    -v "${PYC_ROOT_DIR}:${container_root}" -w "${container_root}"
    "${image}")
fi

pyc_log "building official Ibex-small no-trace model"
if [[ "${host_mode}" == "1" ]]; then
  XDG_CACHE_HOME="${xdg_cache}" XDG_CONFIG_HOME="${xdg_config}" \
    "${fusesoc}" --cores-root="${upstream_dir}" --cores-root="${official_dir}" \
    run --target=sim --setup --build --work-root="${build_dir}" \
    pycircuit:baseline:ibex_official_perf --make_options="-j${jobs}" \
    >"${out_dir}/official_build.log" 2>&1
else
  "${run_in_container[@]}" env \
    "PYTHONPATH=${venv_site_packages}" \
    "XDG_CACHE_HOME=${xdg_cache}" "XDG_CONFIG_HOME=${xdg_config}" \
    python3 "${fusesoc}" \
    --cores-root="${upstream_dir}" --cores-root="${official_dir}" \
    run --target=sim --setup --build --work-root="${build_dir}" \
    pycircuit:baseline:ibex_official_perf --make_options="-j${jobs}" \
    >"${out_dir}/official_build.log" 2>&1
fi

official_exe="${build_dir}/Vibex_official_perf_top"
pyc_cpp="${pyc_run}/ibex_small_cpp"
pyc_verilator="${pyc_run}/verilator/ibex_small_verilator"
pyc_image="${pyc_program_dir}/perf_mix.memh"
for path in "${official_exe}" "${pyc_cpp}" "${pyc_verilator}" "${pyc_image}" "${pyc_trace}"; do
  [[ -e "${path}" ]] || pyc_die "missing comparison artifact: ${path}"
done

run_model() {
  if [[ "${host_mode}" == "1" ]]; then
    "$@"
  else
    "${run_in_container[@]}" "$@"
  fi
}

run_benchmark_model() {
  if [[ -n "${bench_cpu}" ]]; then
    run_model taskset -c "${bench_cpu}" "$@"
  else
    run_model "$@"
  fi
}

{
  echo "upstream_commit=${upstream_commit}"
  echo "upstream_config=small"
  echo "host_uname=$(uname -a)"
  echo "benchmark_cpu=${bench_cpu:-unbound}"
  echo "riscv_gcc=$(${cc} --version | sed -n '1p')"
  if command -v docker >/dev/null 2>&1; then
    echo "docker_image=${image}"
    echo "docker_image_id=$(docker image inspect "${image}" --format '{{.Id}}' 2>/dev/null || true)"
  fi
  run_model verilator --version
  run_model sh -c "lscpu | grep -E 'Model name|Socket\\(s\\)|Core\\(s\\)|Thread\\(s\\)|CPU max MHz'"
} >"${out_dir}/environment.txt"

official_trace="${out_dir}/perf_mix.official.jsonl"
run_model "${official_exe}" --image "${memh}" \
  --iterations "${smoke_iterations}" --trace "${official_trace}" \
  --max-cycles 1000000 | tee "${out_dir}/official_smoke.log"

python3 "${PYC_ROOT_DIR}/flows/tools/verify_ibex_official_equivalence.py" \
  "${pyc_trace}" "${official_trace}" --iterations "${smoke_iterations}" \
  --summary "${out_dir}/equivalence_summary.json"

sha256sum "${pyc_cpp}" "${pyc_verilator}" "${official_exe}" \
  >"${out_dir}/executable_sha256.txt"
run_benchmark_model "${pyc_cpp}" --image "${pyc_image}" --no-trace \
  --iterations "${iterations}" --max-cycles 100000000 >/dev/null
run_benchmark_model "${pyc_verilator}" --image "${pyc_image}" --no-trace \
  --iterations "${iterations}" --max-cycles 100000000 >/dev/null
run_benchmark_model "${official_exe}" --image "${memh}" --no-trace \
  --iterations "${iterations}" --max-cycles 100000000 >/dev/null

run_cpp_trial() {
  local trial="$1"
  run_benchmark_model "${pyc_cpp}" --image "${pyc_image}" --no-trace \
    --iterations "${iterations}" --max-cycles 100000000 \
    | tee "${out_dir}/pyc_cpp_${trial}.log"
}

run_pyc_verilator_trial() {
  local trial="$1"
  run_benchmark_model "${pyc_verilator}" --image "${pyc_image}" --no-trace \
    --iterations "${iterations}" --max-cycles 100000000 \
    | tee "${out_dir}/pyc_verilator_${trial}.log"
}

run_official_trial() {
  local trial="$1"
  run_benchmark_model "${official_exe}" --image "${memh}" --no-trace \
    --iterations "${iterations}" --max-cycles 100000000 \
    | tee "${out_dir}/official_verilator_${trial}.log"
}

for (( trial = 1; trial <= repeats; ++trial )); do
  case $(( trial % 3 )) in
    1)
      run_cpp_trial "${trial}"
      run_pyc_verilator_trial "${trial}"
      run_official_trial "${trial}"
      ;;
    2)
      run_pyc_verilator_trial "${trial}"
      run_official_trial "${trial}"
      run_cpp_trial "${trial}"
      ;;
    0)
      run_official_trial "${trial}"
      run_cpp_trial "${trial}"
      run_pyc_verilator_trial "${trial}"
      ;;
  esac
done

python3 "${PYC_ROOT_DIR}/flows/tools/summarize_ibex_official_performance.py" \
  --log-dir "${out_dir}" --iterations "${iterations}" --repeats "${repeats}" \
  --summary "${out_dir}/performance_summary.json"

python3 - "${out_dir}" "${upstream_commit}" "${image}" "${bench_cpu}" <<'PY'
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
summary = {
    "status": "pass",
    "upstream_commit": sys.argv[2],
    "upstream_config": "small",
    "docker_image": sys.argv[3],
    "cpu_affinity": sys.argv[4] or None,
    "equivalence": json.loads((out / "equivalence_summary.json").read_text()),
    "performance": json.loads((out / "performance_summary.json").read_text()),
}
(out / "summary.json").write_text(
    json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)
print(out / "summary.json")
PY

pyc_log "official Ibex-small comparison passed: ${out_dir}/summary.json"

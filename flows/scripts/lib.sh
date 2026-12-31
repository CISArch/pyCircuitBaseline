#!/usr/bin/env bash
set -euo pipefail

PYC_ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"

pyc_log() {
  echo "[pyc] $*"
}

pyc_warn() {
  echo "[pyc][warn] $*" >&2
}

pyc_die() {
  echo "[pyc][error] $*" >&2
  exit 1
}

# In this standalone library the pyCircuit compiler (pycc + the `pycircuit`
# Python package + runtime C++ headers) is an external dependency, not part of
# this repo.  Point PYC_COMPILER_ROOT at a pyCircuit checkout that has a built
# toolchain (compiler/frontend + build/bin/pycc + install/include/cpp).  It is
# used both to locate `pycc` and to expose the `pycircuit` Python package.
pyc_compiler_root() {
  if [[ -n "${PYC_COMPILER_ROOT:-}" && -d "${PYC_COMPILER_ROOT}" ]]; then
    echo "${PYC_COMPILER_ROOT}"
    return 0
  fi
  return 1
}

pyc_toolchain_root() {
  if [[ -n "${PYC_TOOLCHAIN_ROOT:-}" && -d "${PYC_TOOLCHAIN_ROOT}" ]]; then
    echo "${PYC_TOOLCHAIN_ROOT}"
    return 0
  fi

  if compiler_root="$(pyc_compiler_root 2>/dev/null)"; then
    if [[ -d "${compiler_root}/.pycircuit_out/toolchain/install/include/cpp" ]]; then
      echo "${compiler_root}/.pycircuit_out/toolchain/install"
      return 0
    fi
    if [[ -x "${compiler_root}/build/bin/pycc" || -x "${compiler_root}/build/bin/pycc.exe" ]]; then
      echo "${compiler_root}/build"
      return 0
    fi
    if [[ -x "${compiler_root}/.pycircuit_out/toolchain/build/bin/pycc" ]]; then
      echo "${compiler_root}/.pycircuit_out/toolchain/build"
      return 0
    fi
    if [[ -x "${compiler_root}/bin/pycc" || -x "${compiler_root}/bin/pycc.exe" ]]; then
      echo "${compiler_root}"
      return 0
    fi
  fi

  if [[ -n "${PYCC:-}" && -x "${PYCC}" ]]; then
    local pycc_dir
    pycc_dir="$(cd -- "$(dirname -- "${PYCC}")" && pwd)"
    if [[ "$(basename -- "${pycc_dir}")" == "bin" ]]; then
      echo "$(cd -- "${pycc_dir}/.." && pwd)"
      return 0
    fi
  fi

  local candidates=(
    "${PYC_ROOT_DIR}/.pycircuit_out/toolchain/install"
    "${PYC_ROOT_DIR}/dist/pycircuit"
  )
  local c=""
  for c in "${candidates[@]}"; do
    if [[ -x "${c}/bin/pycc" || -x "${c}/bin/pycc.exe" ]]; then
      echo "${c}"
      return 0
    fi
  done

  return 1
}

pyc_find_pycc() {
  if [[ -n "${PYCC:-}" && -x "${PYCC}" ]]; then
    if root="$(pyc_toolchain_root 2>/dev/null)"; then
      export PYC_TOOLCHAIN_ROOT="${root}"
    fi
    return 0
  fi

  local exe_suffix=""
  case "$(uname -s 2>/dev/null || true)" in
    MINGW*|MSYS*|CYGWIN*) exe_suffix=".exe";;
  esac

  local toolchain_root=""
  if toolchain_root="$(pyc_toolchain_root 2>/dev/null)"; then
    if [[ -x "${toolchain_root}/bin/pycc${exe_suffix}" ]]; then
      export PYC_TOOLCHAIN_ROOT="${toolchain_root}"
      export PYCC="${toolchain_root}/bin/pycc${exe_suffix}"
      return 0
    fi
    if [[ -x "${toolchain_root}/bin/pycc" ]]; then
      export PYC_TOOLCHAIN_ROOT="${toolchain_root}"
      export PYCC="${toolchain_root}/bin/pycc"
      return 0
    fi
  fi

  local candidates=(
    # Preferred install-tree locations.
    "${PYC_ROOT_DIR}/.pycircuit_out/toolchain/install/bin/pycc${exe_suffix}"
    "${PYC_ROOT_DIR}/dist/pycircuit/bin/pycc${exe_suffix}"
    # Legacy build-tree locations.
    "${PYC_ROOT_DIR}/compiler/mlir/build2/bin/pycc${exe_suffix}"
    "${PYC_ROOT_DIR}/build/bin/pycc${exe_suffix}"
    "${PYC_ROOT_DIR}/compiler/mlir/build/bin/pycc${exe_suffix}"
    "${PYC_ROOT_DIR}/build-top/bin/pycc${exe_suffix}"
    # Also allow non-suffixed names in case the environment provides them.
    "${PYC_ROOT_DIR}/.pycircuit_out/toolchain/install/bin/pycc"
    "${PYC_ROOT_DIR}/dist/pycircuit/bin/pycc"
    "${PYC_ROOT_DIR}/compiler/mlir/build2/bin/pycc"
    "${PYC_ROOT_DIR}/build/bin/pycc"
    "${PYC_ROOT_DIR}/compiler/mlir/build/bin/pycc"
    "${PYC_ROOT_DIR}/build-top/bin/pycc"
  )

  # Pick the newest executable among the common build locations. This avoids
  # accidentally grabbing an older `pycc` from a stale build directory.
  local best=""
  local best_mtime=0
  for c in "${candidates[@]}"; do
    if [[ -x "${c}" ]]; then
      local mtime=0
      if mtime="$(stat -f %m "${c}" 2>/dev/null)"; then
        :
      elif mtime="$(stat -c %Y "${c}" 2>/dev/null)"; then
        :
      else
        mtime=0
      fi
      if (( mtime > best_mtime )); then
        best="${c}"
        best_mtime="${mtime}"
      fi
    fi
  done
  if [[ -n "${best}" ]]; then
    export PYCC="${best}"
    if root="$(pyc_toolchain_root 2>/dev/null)"; then
      export PYC_TOOLCHAIN_ROOT="${root}"
    fi
    return 0
  fi

  if command -v pycc >/dev/null 2>&1; then
    export PYCC
    PYCC="$(command -v pycc)"
    if root="$(pyc_toolchain_root 2>/dev/null)"; then
      export PYC_TOOLCHAIN_ROOT="${root}"
    fi
    return 0
  fi

  if command -v pycc.exe >/dev/null 2>&1; then
    export PYCC
    PYCC="$(command -v pycc.exe)"
    if root="$(pyc_toolchain_root 2>/dev/null)"; then
      export PYC_TOOLCHAIN_ROOT="${root}"
    fi
    return 0
  fi

  pyc_die "missing pycc (set PYCC=... or build it with: flows/scripts/pyc build)"
}

pyc_pythonpath() {
  if [[ "${PYC_USE_INSTALLED_PYTHON_PACKAGE:-0}" == "1" ]]; then
    echo "${PYC_PYTHONPATH:-}"
    return 0
  fi

  if [[ -n "${PYC_PYTHONPATH:-}" ]]; then
    echo "${PYC_PYTHONPATH}"
    return 0
  fi

  # In the standalone library the `pycircuit` Python package lives in the
  # external pyCircuit compiler checkout (PYC_COMPILER_ROOT/compiler/frontend).
  # The `designs/` and repo root provide the CPU baseline modules themselves.
  local frontend_dir="${PYC_ROOT_DIR}/compiler/frontend"
  if compiler_root="$(pyc_compiler_root 2>/dev/null)"; then
    frontend_dir="${compiler_root}/compiler/frontend"
  fi
  echo "${frontend_dir}:${PYC_ROOT_DIR}/designs:${PYC_ROOT_DIR}"
}

pyc_out_root() {
  echo "${PYC_ROOT_DIR}/.pycircuit_out"
}

# Stripped BOOM FIRRTL: BOOM_FIR when set, else the file build_boom_fir.sh derives from
# the design sources (generated on first use).
pyc_boom_fir() {
  local fir="${BOOM_FIR:-$(pyc_out_root)/boom/fir/BoomTrimHarness.stripped.fir}"
  if [[ -z "${BOOM_FIR:-}" && ! -s "${fir}" ]]; then
    bash "${PYC_ROOT_DIR}/flows/scripts/build_boom_fir.sh"
  fi
  [[ -s "${fir}" ]] || pyc_die "missing ${fir}"
  echo "${fir}"
}

# Copy TestHarness.fir with the BootROM reset vector retargeted so a direct-load
# bench image can boot without the debug transport.
#
# The literal is matched in either spelling and the replacement keeps the
# spelling of the source: FIRRTL >= 2.4 writes radix literals (0h10040) while
# FIRRTL 1.x (Chisel 3.5, e.g. the ESSENT demo's rocket-chip 3aa01f8) writes
# the string-encoded form ("h10040"), which a 1.x header requires. Exactly one
# match across both spellings is required.
rocket_bench_fir() {
  local src="$1" dst="$2" boot_vector="${3:-80000000}"
  [[ -s "${src}" ]] || return 1
  python3 - "${src}" "${dst}" "${boot_vector}" <<'PY'
import sys
src, dst, boot = sys.argv[1:4]
text = open(src, encoding="utf-8").read()
forms = (
    ("UInt<17>(0h10040)", f"UInt<32>(0h{boot})"),
    ('UInt<17>("h10040")', f'UInt<32>("h{boot}")'),
)
hits = [(old, new, text.count(old)) for old, new in forms]
total = sum(n for _o, _n, n in hits)
if total != 1:
    seen = ", ".join(f"{old}={n}" for old, _new, n in hits)
    sys.exit(f"boot-vector retarget: expected 1 match in total, got {total} ({seen})")
for old, new, n in hits:
    if n:
        text = text.replace(old, new)
open(dst, "w", encoding="utf-8").write(text)
PY
}

# Build a Verilator model executable with one explicit -O3 policy shared by
# the pyCircuit and Chisel backends. Extra arguments are passed to verilator.
# usage: pyc_verilator_build <mdir> <top> <out_name> <cflags> <jobs> ...
pyc_verilator_build() {
  local mdir="$1" top="$2" out_name="$3" cflags="$4" jobs="$5"
  shift 5
  local verilator="${VERILATOR:-verilator}"
  local log="${mdir}/verilator-build.log"
  mkdir -p "${mdir}"
  rm -f "${mdir}/${out_name}"
  "${verilator}" --cc --exe -Wno-fatal -O3 -j "${jobs}" --Mdir "${mdir}" \
    --top-module "${top}" -o "${out_name}" -CFLAGS "${cflags}" "$@" > "${log}" 2>&1 || return 1
  make -C "${mdir}" -f "V${top}.mk" -j "${jobs}" \
    OPT_FAST=-O3 OPT_SLOW=-O3 OPT_GLOBAL=-O3 >> "${log}" 2>&1 || return 1
  [[ -x "${mdir}/${out_name}" ]]
}

# Emit one AUTO_PERF_RESULT line with the program-runner contract fields plus
# the budget report fields. Empty numeric arguments become JSON null.
pyc_emit_result() {
  local case_name="$1" backend="$2" status="$3" cycles="$4" seconds="$5"
  local rate="$6" verdict="$7" completed="${8:-false}" warmup="${9:-0}"
  PYC_RESULT_CASE="${case_name}" PYC_RESULT_BACKEND="${backend}" \
  PYC_RESULT_STATUS="${status}" PYC_RESULT_CYCLES="${cycles}" \
  PYC_RESULT_SECONDS="${seconds}" PYC_RESULT_RATE="${rate}" \
  PYC_RESULT_VERDICT="${verdict}" PYC_RESULT_COMPLETED="${completed}" \
  PYC_RESULT_WARMUP="${warmup}" python3 - <<'PY'
import json
import os


def number(name):
    value = os.environ.get(name, "")
    if value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def integer(name):
    value = os.environ.get(name, "")
    if value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


payload = {
    "case": os.environ["PYC_RESULT_CASE"],
    "backend": os.environ["PYC_RESULT_BACKEND"],
    "status": os.environ["PYC_RESULT_STATUS"],
    "cycles": integer("PYC_RESULT_CYCLES"),
    "seconds": number("PYC_RESULT_SECONDS"),
    "cycles_per_s": number("PYC_RESULT_RATE"),
    "verdict": os.environ.get("PYC_RESULT_VERDICT", ""),
    "elapsed_s": number("PYC_RESULT_SECONDS"),
    "completed": os.environ.get("PYC_RESULT_COMPLETED", "false") == "true",
    "warmup_s": number("PYC_RESULT_WARMUP"),
}
print("AUTO_PERF_RESULT " + json.dumps(payload, separators=(",", ":")))
PY
}

# Build the C++ model for a design directory. Generated designs own their
# pipeline (see flows/scripts/build_rocket.sh); hand-written designs keep using
# the pycircuit frontend. Prints the directory holding the model sources.
pyc_build_model() {
  local design_dir="$1" out_dir="$2" jobs="${3:-8}" logic_depth="${4:-4096}"
  local name
  name="$(basename -- "${design_dir}")"
  if [[ "${name}" == "rocket" ]]; then
    "${PYC_ROOT_DIR}/flows/scripts/build_rocket.sh" --variant bench --out-dir "${out_dir}/rocket" || return 1
    echo "${out_dir}/rocket/bench/model/device/cpp"
    return 0
  fi
  pyc_die "pyc_build_model: no hand-written tb for design '${name}' (only rocket is wired)"
}

# Build one RV64 bench image from workload/benchmarks into OUT/<bench>.{img,elf};
# median is compiled here so MEDIAN_REPEAT is a parameter instead of a source edit.
# Returns non-zero when the build fails.
pyc_build_bench_image() {
  local bench="$1" img_dir="$2"
  local bench_root="${PYC_ROOT_DIR}/workload/benchmarks"
  local gcc objcopy iterations mm_n mm_r
  iterations="${PYC_OPT_BENCH_ITERATIONS:-4}"
  mm_n="${PYC_OPT_MM_N:-24}"
  mm_r="${PYC_OPT_MM_R:-4}"
  mkdir -p "${img_dir}"
  if [[ "${bench}" == "median" ]]; then
    gcc="${RISCV_GCC:?set RISCV_GCC to riscv64-unknown-elf-gcc}"
    objcopy="$(echo "${gcc}" | sed 's/gcc$/objcopy/')"
    local arch=(-march=rv64ima_zicsr -mabi=lp64 -mcmodel=medany)
    local flags=(-O2 -ffreestanding -fno-builtin -nostdlib -nostartfiles
           -fno-strict-aliasing -DNDEBUG -I "${bench_root}/rv32/common")
    local bench_prog="${bench_root}/rocket64/bench"
    mkdir -p "${img_dir}/src/median"
    cp "${bench_root}/rv32/median/median_main.c" "${img_dir}/src/median/"
    "${gcc}" "${arch[@]}" "${flags[@]}" -DMEDIAN_REPEAT="${PYC_OPT_MEDIAN_REPEAT:-4}" \
      -I "${bench_prog}/dataset/median" -I "${bench_root}/rv32/median" \
      "${img_dir}/src/median/median_main.c" "${bench_root}/rv32/median/median.c" \
      -T "${bench_prog}/link.ld" "${bench_prog}/start.S" \
      "${bench_root}/rv32/common/runtime.c" -o "${img_dir}/median.elf" || return 1
    "${objcopy}" -O binary "${img_dir}/median.elf" "${img_dir}/median.img" || return 1
  else
    "${bench_root}/scripts/build_rocket64.sh" --bench "${bench}" --out "${img_dir}" \
      --iterations "${iterations}" --mm-n "${mm_n}" --mm-r "${mm_r}" --runs 1000 || return 1
    if [[ "${bench}" == "dhrystone" && -f "${img_dir}/dhrystone64.img" ]]; then
      mv "${img_dir}/dhrystone64.img" "${img_dir}/dhrystone.img"
      mv "${img_dir}/dhrystone64.elf" "${img_dir}/dhrystone.elf"
    fi
  fi
}

# Run one backend of a bench case under a wall-clock budget and emit its result.
# The outer timeout is only a safety net; the driver/tb exits at its budget.
pyc_run_case_backend() {  # <case> <backend> <log> <outer_timeout_s> <budget_ms> <warmup_ms> <cmd...>
  local case_name="$1" backend="$2" log="$3" outer_timeout="$4" budget_ms="$5" warmup_ms="$6"
  shift 6
  local start_ms end_ms rc elapsed status
  start_ms="$(date +%s%3N)"
  PYC_CASE_BUDGET_MS="${budget_ms}" PYC_CASE_WARMUP_MS="${warmup_ms}" \
    timeout --signal=TERM --kill-after=5s "${outer_timeout}s" "$@" >"${log}" 2>&1
  rc=$?
  end_ms="$(date +%s%3N)"
  cat "${log}"
  if [[ "${rc}" -eq 124 || "${rc}" -eq 137 ]]; then
    elapsed=$(( (end_ms - start_ms) / 1000 ))
    pyc_emit_result "${case_name}" "${backend}" timeout "" "${elapsed}" "" \
      "outer_timeout_${outer_timeout}s" false 0
    return 2
  fi
  if ! grep -q 'AUTO_PERF_RESULT' "${log}"; then
    pyc_emit_result "${case_name}" "${backend}" fail "" "" "" "driver_exit_${rc}" false 0
    return 1
  fi
  status="$(sed -n 's/.*"status":"\([^"]*\)".*/\1/p' "${log}" | tail -n 1)"
  [[ "${status}" == "fail" ]] && return 1
  return 0
}


# fir2pyc checkout for the BOOM flow: FIR2PYC_DIR, else flows/fir2pyc when it names
# the byte lanes of a vector memory by vector index, else the revision pinned in
# designs/boom/spec.json, fetched into .pycircuit_out/boom/fir2pyc.
pyc_boom_fir2pyc() {
  local spec="${PYC_ROOT_DIR}/designs/boom/spec.json" sub="${PYC_ROOT_DIR}/flows/fir2pyc"
  if [[ -n "${FIR2PYC_DIR:-}" ]] || grep -q '_mem_field_op_name' "${sub}/src/fir2pyc/lower.py" 2>/dev/null; then
    echo "${FIR2PYC_DIR:-${sub}}"
    return 0
  fi
  local dir="$(pyc_out_root)/boom/fir2pyc" repo revision
  repo="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["fir2pyc"]["repo"])' "${spec}")"
  revision="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["fir2pyc"]["revision"])' "${spec}")"
  echo "[boom] fir2pyc ${revision} -> ${dir}" >&2
  if [[ ! -d "${dir}/.git" ]]; then
    git init -q "${dir}"
    git -C "${dir}" remote add origin "${repo}"
  fi
  git -C "${dir}" fetch -q --depth 1 origin "${revision}" \
    && git -C "${dir}" checkout -q --detach FETCH_HEAD \
    || pyc_die "cannot fetch fir2pyc ${revision} from ${repo}"
  echo "${dir}"
}


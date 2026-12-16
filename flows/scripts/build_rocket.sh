#!/usr/bin/env bash
# Generate the pyCircuit model for the rocketchip TestHarness.
#
#   third_party/rocketchip  --scripts/elaborate.sh-->  TestHarness.fir
#   third_party/fir2pyc     --emit------------------->  pyc textual MLIR
#   pyc-opt checks                                    (clock domains, comb cycles)
#   pycc --emit=verilog --flatten                     Verilog
#   pycc --emit=cpp                                   C++ model
#
# Every stage is keyed by the .fir sha256 + variant + toolchain versions and
# skipped when the key and the artifacts are unchanged.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rocket] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: build_rocket.sh [--variant bench|dtm] [--out-dir DIR] [--force]
  --variant   bench (default): SimDTM stubbed;  dtm: SimDTM kept as ext_module
  --out-dir   output root (default: .pycircuit_out/rocket)
  --force     ignore cached artifacts
  --boot-vector  reset-vector override (default: bench 80000000, dtm none)
env:
  ROCKETCHIP_DIR       upstream rocket-chip checkout used by elaborate.sh
                       (default: third_party/rocketchip/.work/rocket-chip)
  FIRTOOL              CIRCT firtool 1.62.0 binary (required by fir2pyc)
  ROCKET_FIR           prebuilt TestHarness.fir; skips elaborate (no JVM needed)
  PYC_OPT_LOGIC_DEPTH  pycc --logic-depth (default 4096)
  PYC_DUMP_PASS_IR     optional dir; the cpp emit keeps one IR snapshot per
                       pass under <dir>/cpp (PYC_DUMP_PASS_IR_PHASE / _MAX_LINES)
EOF
}

variant="bench"
out=""
force=0
boot_vector="auto"
need_value() { [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --variant) need_value "$@"; variant="$2"; shift 2;;
    --out-dir) need_value "$@"; out="$2"; shift 2;;
    --force) force=1; shift;;
    --boot-vector) need_value "$@"; boot_vector="$2"; shift 2;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done
case "${variant}" in
  bench|dtm) ;;
  *) usage; pyc_die "unknown variant: ${variant} (bench|dtm)";;
esac

pyc_find_pycc
repo_root="${PYC_ROOT_DIR}"
rocket_dir="${repo_root}/designs/rocket"
spec_json="${rocket_dir}/spec.json"
rc_dir="${repo_root}/third_party/rocketchip"
f2p_dir="${repo_root}/third_party/fir2pyc"
logic_depth="${PYC_OPT_LOGIC_DEPTH:-4096}"
out="${out:-$(pyc_out_root)/rocket}"
mkdir -p "${out}"
out="$(cd -- "${out}" && pwd)"

[[ -f "${spec_json}" ]] || pyc_die "missing ${spec_json}"
[[ -x "${PYCC}" ]] || pyc_die "missing pycc"
pyc_opt="${PYC_OPT:-$(dirname -- "${PYCC}")/pyc-opt}"
[[ -x "${pyc_opt}" ]] || pyc_die "missing pyc-opt (set PYC_OPT=...)"
[[ -n "${FIRTOOL:-}" && -x "${FIRTOOL}" ]] || pyc_die "missing FIRTOOL (CIRCT firtool 1.62.0)"
[[ -f "${f2p_dir}/src/fir2pyc/cli.py" ]] || pyc_die "missing fir2pyc submodule (git submodule update --init)"

spec_field() {
  python3 - "${spec_json}" "$1" <<'PY'
import json, sys
cur = json.load(open(sys.argv[1]))
for part in sys.argv[2].split("."):
    cur = cur[part]
print(cur)
PY
}
expected_sha="$(spec_field expected.firSha256)"
top="$(spec_field top)"
mem_cap="$(spec_field fir2pyc.commonParams.--mem-reg-bank-cap)"

toolchain_key() {
  {
    "${PYCC}" --version 2>&1 | sed -n '1,3p'
    "${pyc_opt}" --version 2>&1 | sed -n '1,3p'
    "${FIRTOOL}" --version 2>&1 | sed -n '1,2p'
    python3.11 --version 2>&1
  } | tr '\n' ' '
}

# ---------------------------------------------------------------- 1. FIRRTL
fir="${out}/fir/TestHarness.fir"
if [[ -s "${fir}" ]]; then
  :
elif [[ -n "${ROCKET_FIR:-}" && -s "${ROCKET_FIR}" ]]; then
  mkdir -p "$(dirname -- "${fir}")"
  cp -f "${ROCKET_FIR}" "${fir}"
  say "fir: reused prebuilt ${ROCKET_FIR}"
else
  say "elaborate: ${rc_dir}/scripts/elaborate.sh"
  rm -rf "${out}/fir-build"
  (
    cd "${repo_root}"
    BUILD_DIR="${out}/fir-build" \
    ROCKETCHIP_DIR="${ROCKETCHIP_DIR:-${rc_dir}/.work/rocket-chip}" \
      bash "${rc_dir}/scripts/elaborate.sh"
  ) || pyc_die "elaborate.sh failed (set ROCKETCHIP_DIR to an existing rocket-chip checkout to reuse it)"
  mkdir -p "${out}/fir"
  if [[ -s "${out}/fir-build/elaborate/TestHarness.fir" ]]; then
    cp -f "${out}/fir-build/elaborate/TestHarness.fir" "${fir}"
  else
    cp -f "${out}/fir-build/rocket.fir" "${fir}"
  fi
fi
actual_sha="$(sha256sum "${fir}" | cut -d' ' -f1)"
if [[ "${actual_sha}" != "${expected_sha}" ]]; then
  pyc_die ".fir sha256 mismatch: expected ${expected_sha}, got ${actual_sha} (${fir})"
fi
say "fir: ${fir} sha256 ${actual_sha}"

# ---------------------------------------------------------------- variant args
case "${variant}" in
  bench)
    # The bench variant has no DTM to set the PC, so retarget the BootROM reset
    # vector at the RAM base and boot the loaded image directly.
    emit_args=(--stub-extmodules)
    [[ "${boot_vector}" == "auto" ]] && boot_vector="80000000"
    ;;
  dtm)
    emit_args=(--stub-extmodules --keep-extmodules SimDTM --ext-registered SimDTM)
    [[ "${boot_vector}" == "auto" ]] && boot_vector=""
    ;;
esac
vdir="${out}/${variant}"
mlir="${vdir}/rocket.mlir"
mkdir -p "${vdir}"

# fir2pyc's --rewrite-literal cannot lex lines carrying @[source] annotations,
# so the bench boot vector is retargeted on a copy of the verified .fir.
emit_fir="${fir}"
if [[ -n "${boot_vector}" ]]; then
  emit_fir="${vdir}/TestHarness.${variant}.fir"
  python3 - "${fir}" "${emit_fir}" "UInt<17>(0h10040)" "UInt<32>(0h${boot_vector})" <<'PY'
import sys
src, dst, old, new = sys.argv[1:5]
text = open(src, encoding="utf-8").read()
n = text.count(old)
if n != 1:
    sys.exit(f"boot-vector retarget: expected 1 match for {old}, got {n}")
open(dst, "w", encoding="utf-8").write(text.replace(old, new))
PY
  [[ $? -eq 0 ]] || pyc_die "boot-vector retarget failed"
fi
key="$(printf '%s\n' "$(sha256sum "${emit_fir}" | cut -d' ' -f1)" "${variant}" "${top}" "${mem_cap}" "${logic_depth}" \
  "$(toolchain_key)" "${emit_args[*]}" | sha256sum | cut -d' ' -f1)"
stamp() { [[ -s "$1" && "$(cat "$1" 2>/dev/null)" == "${key}" ]]; }
mark() { printf '%s\n' "${key}" > "$1"; }

# ---------------------------------------------------------------- 2. emit
if [[ "${force}" -eq 1 ]] || ! stamp "${vdir}/.emit.key" || [[ ! -s "${mlir}" ]]; then
  say "emit: variant=${variant} args=${emit_args[*]}"
  rm -f "${vdir}/.emit.key"
  PYTHONPATH="${f2p_dir}/src" PYTHONDONTWRITEBYTECODE=1 \
    python3.11 -m fir2pyc.cli emit "${emit_fir}" --top "${top}" \
      --mem-reg-bank-cap "${mem_cap}" "${emit_args[@]}" -o "${mlir}" \
    || pyc_die "fir2pyc emit failed (variant ${variant})"
  mark "${vdir}/.emit.key"
else
  say "emit: cached (${mlir})"
fi

# ---------------------------------------------------------------- 3. checks
if [[ "${force}" -eq 1 ]] || ! stamp "${vdir}/.checks.key" || [[ -s "${vdir}/checks.failed" ]]; then
  rm -f "${vdir}/.checks.key" "${vdir}/checks.failed"
  mkdir -p "${vdir}/checks"
  check_rc() {
    local name="$1"; shift
    local log="${vdir}/checks/${name}.log"
    if "$@" >"${log}" 2>&1; then
      say "check ${name}: rc=0"
    else
      local rc=$?
      say "check ${name}: rc=${rc} (log: ${log})"
      tail -n 20 "${log}" >&2
      echo "${name} rc=${rc}" >> "${vdir}/checks.failed"
    fi
  }
  check_rc clock-domains "${pyc_opt}" "${mlir}" --pyc-check-clock-domains -o "${vdir}/checks/clock-domains.mlir"
  check_rc comb-cycles "${pyc_opt}" "${mlir}" --pyc-check-comb-cycles -o "${vdir}/checks/comb-cycles.mlir"
  check_rc pyc-opt "${pyc_opt}" "${mlir}" -o "${vdir}/checks/pyc-opt.mlir"
  [[ ! -s "${vdir}/checks.failed" ]] || pyc_die "pyc-opt checks failed: $(tr '\n' ' ' < "${vdir}/checks.failed")"
  mark "${vdir}/.checks.key"
else
  say "checks: cached"
fi

# ---------------------------------------------------------------- 4. verilog
vlog_dir="${vdir}/model/device/verilog"
if [[ "${force}" -eq 1 ]] || ! stamp "${vdir}/.verilog.key" || ! ls "${vlog_dir}"/*.v >/dev/null 2>&1; then
  say "pycc: verilog -> ${vlog_dir}"
  rm -rf "${vlog_dir}"; mkdir -p "${vlog_dir}"
  rm -f "${vdir}/.verilog.key"
  "${PYCC}" "${mlir}" --emit=verilog --flatten --out-dir "${vlog_dir}" \
    --logic-depth="${logic_depth}" || pyc_die "pycc verilog emit failed"
  mark "${vdir}/.verilog.key"
else
  say "verilog: cached (${vlog_dir})"
fi

# ---------------------------------------------------------------- 5. cpp
cpp_dir="${vdir}/model/device/cpp"
emit_cpp() {
  "${PYCC}" "${mlir}" --emit=cpp --flatten --out-dir "${cpp_dir}" --cpp-split=module \
    --cpp-compile-budget=false --logic-depth="${logic_depth}" "$@"
}
# PYC_DUMP_PASS_IR=<dir> keeps one IR snapshot per pass of the cpp emit in <dir>/cpp.
pass_ir_args=()
if [[ -n "${PYC_DUMP_PASS_IR:-}" ]]; then
  mkdir -p "${PYC_DUMP_PASS_IR}/cpp"
  pass_ir_args=(--dump-pass-ir="${PYC_DUMP_PASS_IR}/cpp"
    "--dump-pass-ir-phase=${PYC_DUMP_PASS_IR_PHASE:-after}"
    "--dump-pass-ir-max-lines=${PYC_DUMP_PASS_IR_MAX_LINES:-5000}")
fi
if [[ "${force}" -eq 1 ]] || ! stamp "${vdir}/.cpp.key" || ! ls "${cpp_dir}"/*.cpp >/dev/null 2>&1; then
  say "pycc: cpp -> ${cpp_dir}"
  rm -rf "${cpp_dir}"; mkdir -p "${cpp_dir}"
  rm -f "${vdir}/.cpp.key"
  if ! emit_cpp ${pass_ir_args[@]+"${pass_ir_args[@]}"}; then
    # The dump is diagnostics only: it must never fail the emit.
    [[ ${#pass_ir_args[@]} -eq 0 ]] && pyc_die "pycc cpp emit failed"
    say "pass IR dump broke the emit; retrying without it"
    rm -rf "${cpp_dir}"; mkdir -p "${cpp_dir}"
    emit_cpp || pyc_die "pycc cpp emit failed"
  fi
  mark "${vdir}/.cpp.key"
else
  say "cpp: cached (${cpp_dir})"
fi

# ---------------------------------------------------------------- summary
vlog_files="$(find "${vlog_dir}" -type f -name '*.v' | wc -l)"
cpp_files="$(find "${cpp_dir}" -type f \( -name '*.cpp' -o -name '*.hpp' \) | wc -l)"
vlog_bytes="$(du -sb "${vlog_dir}" | cut -f1)"
cpp_bytes="$(du -sb "${cpp_dir}" | cut -f1)"
vlog_sha="$(find "${vlog_dir}" -type f -name '*.v' -print0 | sort -z | xargs -0 sha256sum | sort -k2 | sha256sum | cut -d' ' -f1)"
cpp_sha="$(find "${cpp_dir}" -type f \( -name '*.cpp' -o -name '*.hpp' \) -print0 | sort -z | xargs -0 sha256sum | sort -k2 | sha256sum | cut -d' ' -f1)"
mlir_sha="$(sha256sum "${mlir}" | cut -d' ' -f1)"
mlir_bytes="$(stat -c%s "${mlir}")"

say "variant=${variant} fir_sha256=${actual_sha}"
say "mlir    ${mlir} bytes=${mlir_bytes} sha256=${mlir_sha}"
say "verilog ${vlog_dir} files=${vlog_files} bytes=${vlog_bytes} sha256=${vlog_sha}"
say "cpp     ${cpp_dir} files=${cpp_files} bytes=${cpp_bytes} sha256=${cpp_sha}"
say "checks  clock-domains=rc0 comb-cycles=rc0 pyc-opt=rc0"

cat <<EOF
ROCKET_BUILD variant=${variant}
ROCKET_FIR ${fir} sha256=${actual_sha}
ROCKET_MLIR ${mlir} bytes=${mlir_bytes} sha256=${mlir_sha}
ROCKET_VERILOG ${vlog_dir} files=${vlog_files} bytes=${vlog_bytes} sha256=${vlog_sha}
ROCKET_CPP ${cpp_dir} files=${cpp_files} bytes=${cpp_bytes} sha256=${cpp_sha}
EOF
exit 0

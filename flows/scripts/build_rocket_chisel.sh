#!/usr/bin/env bash
# Generate the Chisel/firtool SystemVerilog for the rocket TestHarness bench
# variant and build its Verilator C++ simulation model.
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

say() { echo "[rocket-chisel] $*" >&2; }

usage() {
  cat >&2 <<'EOF'
usage: build_rocket_chisel.sh [--out-dir DIR] [--bench-fir FILE] [--force]
  --out-dir    output root (default: .pycircuit_out/rocket)
  --bench-fir  prebuilt bench-mode TestHarness.fir (default:
               <out>/bench/TestHarness.bench.fir, else derived from the
               verified TestHarness.fir)
  --force      ignore cached artifacts
EOF
}

out=""
bench_fir=""
force=0
need_value() { [[ $# -ge 2 ]] || { usage; pyc_die "missing value for $1"; }; }
while [[ $# -gt 0 ]]; do
  case "$1" in
    --out-dir) need_value "$@"; out="$2"; shift 2;;
    --bench-fir) need_value "$@"; bench_fir="$2"; shift 2;;
    --force) force=1; shift;;
    -h|--help) usage; exit 0;;
    *) usage; pyc_die "unknown argument: $1";;
  esac
done

out="${out:-$(pyc_out_root)/rocket}"
mkdir -p "${out}"
out="$(cd -- "${out}" && pwd)"

firtool="${FIRTOOL:-}"
if [[ -z "${firtool}" ]]; then
  firtool="$(command -v firtool 2>/dev/null || true)"
fi
if [[ -n "${firtool}" && ! -x "${firtool}" ]]; then
  firtool="$(command -v "${firtool}" 2>/dev/null || true)"
fi
[[ -n "${firtool}" && -x "${firtool}" ]] || pyc_die "missing firtool (set FIRTOOL)"
verilator="${VERILATOR:-verilator}"
command -v "${verilator}" >/dev/null 2>&1 || pyc_die "missing verilator"

rc_dir="${PYC_ROOT_DIR}/designs/rocket/rocketchip"
verilog_script="${rc_dir}/scripts/verilog.sh"
tools_dir="${PYC_ROOT_DIR}/designs/rocket/tools"
chisel_tools="${tools_dir}/chisel"
tb="${tools_dir}/tb_rocket_bench_chisel.cpp"
[[ -f "${verilog_script}" ]] || pyc_die "missing ${verilog_script} (update designs/rocket/rocketchip submodule)"
for f in "${tb}" "${tools_dir}/SimDTM.v" "${chisel_tools}/EICG_wrapper.v" \
         "${chisel_tools}/plusarg_reader.v" "${chisel_tools}/dpi_stub.cc"; do
  [[ -f "${f}" ]] || pyc_die "missing ${f}"
done

# Resolve/derive the bench-mode FIRRTL (reset vector 0x80000000).
if [[ -n "${bench_fir}" ]]; then
  [[ -s "${bench_fir}" ]] || pyc_die "missing bench FIR: ${bench_fir}"
else
  bench_fir="${out}/bench/TestHarness.bench.fir"
  if [[ ! -s "${bench_fir}" ]]; then
    base_fir=""
    for cand in "${out}/fir/TestHarness.fir" "${ROCKET_FIR:-}" \
                "${rc_dir}/build/rocket.fir" \
                "${rc_dir}/.work/rocket-chip/build/rocket.fir"; do
      if [[ -n "${cand}" && -s "${cand}" ]]; then base_fir="${cand}"; break; fi
    done
    [[ -n "${base_fir}" ]] || pyc_die "no TestHarness.fir found; pass --bench-fir or set ROCKET_FIR"
    spec_json="${ROCKET_SPEC:-${PYC_ROOT_DIR}/designs/rocket/spec.json}"
    if [[ -f "${spec_json}" ]]; then
      expected_sha="$(python3 - "${spec_json}" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["expected"]["firSha256"])
PY
)"
      actual_sha="$(sha256sum "${base_fir}" | cut -d' ' -f1)"
      [[ "${actual_sha}" == "${expected_sha}" ]] || pyc_die ".fir sha256 mismatch: expected ${expected_sha}, got ${actual_sha} (${base_fir})"
    fi
    mkdir -p "$(dirname -- "${bench_fir}")"
    rocket_bench_fir "${base_fir}" "${bench_fir}" || pyc_die "boot-vector retarget failed"
  fi
fi

chisel_dir="${out}/chisel"
verilog_dir="${chisel_dir}/verilog"
patched="${chisel_dir}/TestHarness.bench.v"
obj_dir="${chisel_dir}/obj"
exe="${obj_dir}/rocket_bench_chisel_vl"
mkdir -p "${chisel_dir}"

firtool_ver="$("${firtool}" --version 2>&1 | grep -m1 'CIRCT' || true)"
verilator_ver="$("${verilator}" --version 2>&1 | head -1)"
src_hash="$(sha256sum "${bench_fir}" "${tb}" "${tools_dir}/SimDTM.v" \
  "${chisel_tools}/EICG_wrapper.v" "${chisel_tools}/plusarg_reader.v" \
  "${chisel_tools}/dpi_stub.cc" "${verilog_script}" | sha256sum | cut -d' ' -f1)"
key="$(printf '%s\n' "${src_hash}" "${firtool_ver}" "${verilator_ver}" | sha256sum | cut -d' ' -f1)"
stamp() { [[ -s "$1" && "$(cat "$1" 2>/dev/null)" == "${key}" ]]; }

if [[ "${force}" -eq 0 ]] && stamp "${chisel_dir}/.build.key" && \
   [[ -x "${exe}" && -s "${patched}" && -s "${verilog_dir}/TestHarness.v" ]]; then
  say "cached (${exe})"
else
  rm -f "${chisel_dir}/.build.key"
  rm -rf "${obj_dir}"
  mkdir -p "${verilog_dir}" "${obj_dir}"

  say "firtool: ${bench_fir} -> ${verilog_dir}/TestHarness.v"
  FIRTOOL="${firtool}" bash "${verilog_script}" --fir "${bench_fir}" \
    --out-dir "${verilog_dir}" || pyc_die "firtool verilog generation failed"

  python3 - "${verilog_dir}/TestHarness.v" "${patched}" <<'PY'
import sys

src, dst = sys.argv[1:3]
text = open(src, encoding="utf-8").read()
if "40'h80000000" not in text:
    sys.exit("bench reset vector 0x80000000 not found in generated Verilog")
# The 512-entry RAM is made public in every module that has one: other designs
# keep arrays of that size too, and only the MMIO one is read by the testbench.
replacements = (
    ("  reg [63:0] Memory[0:33554431];",
     "  reg [63:0] Memory[0:33554431] /*verilator public_flat_rw*/;"),
    ("  reg [63:0] Memory[0:511];",
     "  reg [63:0] Memory[0:511] /*verilator public_flat_rw*/;"),
)
for old, new in replacements:
    n = text.count(old)
    if n < 1:
        sys.exit(f"expected at least 1 match for {old!r}, got {n}")
    text = text.replace(old, new)
open(dst, "w", encoding="utf-8").write(text)
PY
  [[ $? -eq 0 ]] || pyc_die "generated Verilog patch failed"

  jobs="${PYC_OPT_BUILD_JOBS:-$(nproc)}"
  say "verilator: ${patched} -> ${exe}"
  pyc_verilator_build "${obj_dir}" TestHarness rocket_bench_chisel_vl \
    "-O3 -DNDEBUG -std=c++17 -I${tools_dir}" "${jobs}" \
    +define+PRINTF_COND=0 \
    "${patched}" "${tools_dir}/SimDTM.v" \
    "${chisel_tools}/EICG_wrapper.v" "${chisel_tools}/plusarg_reader.v" \
    "${chisel_tools}/dpi_stub.cc" "${tb}" \
    || { tail -n 30 "${obj_dir}/verilator-build.log" >&2; pyc_die "Verilator model build failed"; }
  [[ -x "${exe}" ]] || pyc_die "missing ${exe}"
  printf '%s\n' "${key}" > "${chisel_dir}/.build.key"
fi

vsha="$(sha256sum "${verilog_dir}/TestHarness.v" | cut -d' ' -f1)"
say "chisel verilog sha256=${vsha} exe=${exe}"
cat <<EOF
ROCKET_CHISEL_VERILOG ${verilog_dir}/TestHarness.v sha256=${vsha}
ROCKET_CHISEL_BIN ${exe}
EOF
exit 0

#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
baseline_dir="$(cd -- "${script_dir}/.." && pwd)"
repo_dir="$(cd -- "${baseline_dir}/../../.." && pwd)"
out_dir="${PYC_IBEX_PROGRAM_OUT:-${repo_dir}/.pycircuit_out/ibex-small/programs}"
cc="${RISCV_GCC:-riscv64-unknown-elf-gcc}"
objcopy="${RISCV_OBJCOPY:-riscv64-unknown-elf-objcopy}"
objdump="${RISCV_OBJDUMP:-riscv64-unknown-elf-objdump}"

mkdir -p "${out_dir}"

# GCC 9 predates the mandatory multi-letter extension spelling used by newer
# toolchains.  In that compiler Zicsr is still part of the base ISA, so dropping
# only the unsupported march suffix preserves the generated instructions.
zicsr_march_supported=1
if ! "${cc}" -march=rv32i_zicsr -mabi=ilp32 -x assembler -c /dev/null \
  -o /dev/null >/dev/null 2>&1; then
  zicsr_march_supported=0
fi

build_program() {
  local name="$1"
  local march="$2"
  local source="${baseline_dir}/programs/${name}.S"
  local elf="${out_dir}/${name}.elf"
  local binary="${out_dir}/${name}.bin"
  local memh="${out_dir}/${name}.memh"
  local effective_march="${march}"

  if [[ "${zicsr_march_supported}" == "0" && "${march}" == *_zicsr ]]; then
    effective_march="${march%_zicsr}"
  fi

  "${cc}" \
    -march="${effective_march}" -mabi=ilp32 -mcmodel=medany \
    -nostdlib -nostartfiles -static \
    -Wl,--build-id=none -Wl,--no-relax -Wl,-T,"${baseline_dir}/programs/link.ld" \
    "${source}" -o "${elf}"
  "${objcopy}" -O binary "${elf}" "${binary}"
  "${objdump}" -d -M no-aliases "${elf}" > "${out_dir}/${name}.dis"
  python3 "${script_dir}/bin_to_memh.py" "${binary}" "${memh}"
  printf '[ibex-program] %s march=%s effective_march=%s bytes=%s\n' \
    "${name}" "${march}" "${effective_march}" "$(wc -c < "${binary}")"
}

build_program rv32i_smoke rv32i
build_program rv32m_smoke rv32im
build_program zicsr_smoke rv32i_zicsr
build_program zicsr_illegal rv32i_zicsr
build_program zca_smoke rv32imc_zicsr
build_program zca_illegal rv32imc_zicsr
build_program perf_mix rv32imc_zicsr

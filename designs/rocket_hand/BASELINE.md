# rocketchip — single-cycle RV64IMA+Zicsr core (soc_vn)

Single-cycle von Neumann RV64IMA+Zicsr core written in pyCircuit. Program and
data live in one flat address space backed by two async_mem instances (imem
32 KiB at 0x80000000, dmem 32 KiB + stack window at 0x80008000); the CPU issues
fetch/load/store requests every cycle instead of reading a combinational ROM.

## Provenance

Rewritten from the standalone `pycircuit-rocketchip` repository (hand-written
pyCircuit RocketChip work):

| item | commit |
|---|---|
| implementation finalized | `9252d09` — `rocket/soc_vn: zicsr + machine trap; riscv-tests compliance 85/86` |
| tree snapshot imported into this repo | `e1ef1d5` (`workload/`, `tests/`; `soc_vn.py` taken from `e1ef1d5^`) |
| this repo import commit | `41b2d47` |

The core implementation lives in this repo at `designs/rocket_hand/`; this
directory (`designs/baselines/rocketchip/`) holds the tb, programs, tools
and docs deliverables.

## Contents

- `designs/rocket_hand/soc_vn.py` — the core (`soc_vn` module); `designs/rocket_hand/isa.py` — immediate encodings.
- `tb/test_soc_vn.py` — pyCircuit testbench wrapper (`build()` entry).
- `programs/` — self-checking M/A smoke assembly, Dhrystone sources
  (standard sext-LUI semantics, stack via `la`), riscv-tests link script.
- `tools/` — C++ drivers: `driver_rvt` (riscv-tests tohost verdict),
  `driver_m`/`driver_a` (self-checking M/A smoke), `driver_vn_dhry`
  (Dhrystone benchmark + globals check), `driver_dump`/`driver_trace2`
  (debugging helpers).

## Verification status

- riscv-tests rv64ui/rv64um/rv64ua p-series: **85 PASS, 1 skip** (fence_i,
  Zifencei out of scope).
- Dhrystone: benchmark completes, all reference globals pass.
- Machine trap: ecall/ebreak trap through mtvec with mepc/mcause, mret.

## Usage

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit-checkout   # built pycc
flows/scripts/run_soc_vn_compliance.sh                 # riscv-tests suite
flows/scripts/run_soc_vn_dhrystone.sh                  # Dhrystone benchmark
```

`run_soc_vn_compliance.sh` needs a riscv-tests checkout (`RISCV_TESTS_DIR`,
with the `env` submodule initialized) and a riscv64-unknown-elf toolchain
(`RISCV_GCC`).

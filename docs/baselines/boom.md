# boom baseline

## Summary

The upstream rocket-chip `TestHarness` with one MediumBOOM core in place of the Rocket
core: the BOOM v4 sources of `riscv-boom/riscv-boom` at 075c6a95c6 and rocket-chip
ece7b9ad5 are elaborated with `boomtrim.MediumBoomConfig` (`designs/boom/scala`), Chisel
6.7.0 and Scala 2.13.12, then stripped of the printf / assert statements. The system
perimeter (debug module, BootROM, CLINT, MMIO and slave ports) is the one the Rocket
baseline uses, so both baselines run the same images through the same flow.

`make boom-fir` (`flows/scripts/build_boom_fir.sh`) writes the stripped FIRRTL to
`.pycircuit_out/boom/fir/TestHarness.fir` and checks its sha256 against
`designs/boom/spec.json` (`9242d2ec06f03a50…`); `BOOM_FIR` names a prebuilt file
instead. `flows/scripts/run_boom_bench_case.sh` hands that file to the Rocket bench flow
(`ROCKET_FIR`, `ROCKET_SPEC`, `ROCKET_OUT`, `BENCH_CASE_DIR`), which builds the models
under `.pycircuit_out/boom/rocket/` and runs the RV64 bench cases of
`workload/benchmarks` on three backends:

| Backend | Pipeline | Testbench |
| --- | --- | --- |
| `verilator_chisel` | `firtool` → SystemVerilog → Verilator | `designs/rocket/tools/tb_rocket_bench_chisel.cpp` |
| `cpp` | `fir2pyc` → pyc MLIR → `pycc --emit=cpp --flatten --cpp-split=module` → `g++ -O3` | `designs/rocket/tools/driver_bench.cpp` |
| `verilator` | the same MLIR → `pycc --emit=verilog --flatten` → Verilator | `designs/rocket/tools/tb_rocket_bench.cpp` |

The bench variant is the Rocket one: `--stub-extmodules` replaces `SimDTM`,
`EICG_wrapper` and `plusarg_reader` with constants, and the BootROM reset vector
`0x10040` is retargeted to `0x80000000` so the loaded image boots directly. No image
rewrite is needed: the halt addresses hold a stub that writes a sentinel into MMIO.

## Entry points

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit   # pycc, runtime headers, runtime/verilog
export FIRTOOL=/path/to/firtool-1.62.0/bin/firtool
export RISCV_GCC=riscv64-unknown-elf-gcc
export ROCKET_CHIP_DIR=/path/to/rocket-chip   # optional; default: cloned under .pycircuit_out/boom

make boom-fir                                # FIRRTL of the design (JDK 17 and mill required)
make boom-bench BENCH=coremark              # one case on the three backends
flows/scripts/run_boom_bench_case.sh --bench coremark --with-chisel
```

Every backend runs under the wall-clock budget `PYC_CASE_BUDGET_MS` and prints an
`AUTO_PERF_RESULT` line; a run that does not finish in time reports the cycles it
reached (`completed: false`). The first case builds the models (about 25 minutes: fir2pyc
emit 7.7 min, C++ compile 13 min, Verilator models 2 min); later cases reuse them.

## Verification

Toolchain: pycc from pyCircuit dev@502d731 with the C++ emitter of PR #202, fir2pyc
main 0c253c3, firtool 1.62.0, Verilator 5.050; one process per model.

The three backends agree on the cycle count from reset release to the halt of the
program on the six bench cases (`halt_ok`).

| Case | Cycles to halt | Chisel Verilator | pyCircuit Verilog | pyCircuit C++ |
| --- | ---: | --- | --- | --- |
| dhrystone | 260,201 | pass | pass | pass |
| coremark | 1,017,596 | pass | pass | 619,520 at the budget |
| mm | 312,930 | pass | pass | pass |
| multiply | 149,294 | pass | pass | pass |
| qsort | 246,746 | pass | pass | pass |
| median | 67,484 | pass | pass | pass |

Wall time of one run: pyCircuit C++ 6 s (median) to 41 s (mm), pyCircuit Verilog 3 s to
14 s, Chisel Verilator 1 s to 6 s. The pyCircuit C++ model runs at 7.6–15.6 kcycles/s,
the pyCircuit Verilog model at 22–24 kcycles/s and the Chisel Verilator model at
57–58 kcycles/s; the C++ model needs a larger budget for coremark, as the Rocket
baseline does.

## Requirements

- **fir2pyc** with CISArch/fir2pyc PR #61 and PR #62 (the submodule is at fir2pyc main
  0c253c3): `mem_1` is the low byte of a word, which the byte-lane indexing of the
  Rocket testbenches assumes, and the storage ops of a module keep unique names.
- **pycc surface**: the pyCircuit C++ testbench advances a cycle with one `dut.step()`,
  the cycle the generated models expose, as `designs/rocket/tools/driver_bench.cpp` does.


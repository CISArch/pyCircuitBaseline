# designs/boom — imported BOOM (BoomTrimHarness) via fir2pyc → pycc

`BoomTrimHarness` (MediumBOOM on the RocketChip `ExampleRocketSystem` perimeter) is elaborated
from the pinned upstream sources and built into three models that run the RV64 bench cases of
`workload/benchmarks`, the same images the Rocket bench cases run:

| Model | Path | Binary |
| --- | --- | --- |
| Golden | `.fir` → `firtool` → SystemVerilog → Verilator | `.pycircuit_out/boom/gold/gold_run` |
| pyCircuit C++ | `.fir` → `fir2pyc` → pyc MLIR → `pycc --emit=cpp` → `g++` | `.pycircuit_out/boom/soc_run` |
| pyCircuit Verilog | the same MLIR → `pycc --emit=verilog` → Verilator | `.pycircuit_out/boom/dut_verilog/dut_verilog_run` |

## Contents

| Path | Role |
| --- | --- |
| `riscv-boom/` | upstream BOOM sources (git submodule, `riscv-boom/riscv-boom` at 075c6a95c6) |
| `scala/` | trim harness: `BoomTrimHarness`, `MediumBoomTrimConfig` and the `ElaborateMain` entry point |
| `scripts/strip_fir.py` | removes the printf / assert / assume / cover statements (and the `when` blocks they emptied) from the elaborated FIRRTL; no logic line differs |
| `spec.json` | design contract: pinned revisions, toolchain and the sha256 the generated FIRRTL must have |
| `tools/bench_image.py` | turns a bench image of `workload/benchmarks` into the `readmemh` file the drivers load (see Bench cases) |
| `tools/bench_case.hpp` | halt-address detection, wall-clock budget and `AUTO_PERF_RESULT` line of the bench cases |
| `tools/soc_run.cpp` | pyCircuit C++ driver |
| `tools/gold_run.cpp` | golden driver (Verilator) |
| `tools/dut_verilog_run.cpp` | pyCircuit Verilog driver (Verilator) |
| `tools/gen_gold_tb.py`, `tools/gen_dut_verilog_tb.py` | write the `SocTop.sv` wrapper (loads the image into main memory) and the Verilator filelist |
| `tools/check_instance_result_types.py` | pre-pycc check: every `pyc.instance` result type against its callee signature |
| `tools/driver_boom_dhry.cpp`, `tools/pack_hex.py`, `tb/tb_boom_dhry.v`, `programs/dhrystone*.img`, `patches/` | legacy Dhrystone harness (see the last section) |

The programs are RV64 bare-metal images linked at 0x80000000: the `t_*` tests are hand-written,
the `b_*` set is riscv-tests `benchmarks` and EEMBC CoreMark with a bare-metal shim.

## Build and run

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit   # pycc, runtime headers, runtime/verilog
export FIRTOOL=/path/to/firtool-1.62.0/bin/firtool

make boom-fir        # design sources -> .pycircuit_out/boom/fir/BoomTrimHarness.stripped.fir (JDK 17, mill)
make boom-gold       # golden
make boom-build      # fir2pyc emit, instance check, pycc C++ model, driver
make boom-verilog    # pycc Verilog model and its Verilator driver
```

The scripts are `flows/scripts/build_boom_gold.sh`, `build_boom.sh` and `build_boom_verilog.sh`;
each takes `--out-dir DIR` (default `.pycircuit_out/boom`). `build_boom.sh` takes the skip words
`skip-emit`, `skip-check` and `skip-pycc` to keep the artifact of that stage.
`build_boom_verilog.sh` reuses the `BoomTrimHarness.mlir` written by `build_boom.sh`.

The build scripts take the FIRRTL from `BOOM_FIR` when it is set and otherwise from
`.pycircuit_out/boom/fir/BoomTrimHarness.stripped.fir`, generating it on first use.
`build_boom_fir.sh` compiles `riscv-boom/src/main/scala/v4` and `scala/` against the
assembly jar of the rocket-chip revision pinned in `spec.json` (checked out under
`.pycircuit_out/boom/rocket-chip` or `ROCKET_CHIP_DIR`; this is not the
`designs/rocket/rocketchip` pin), elaborates the harness and strips the result. It
fails when the sha256 differs from `spec.json`.

All drivers take the same plusargs and exit 0 on pass (`tohost == 1`), 2 when the program
failed, 3 on timeout and 4 on a usage error:

```
+memhex=<img.hex>       required
+maxcycles=<n>          default 20000000
+reset_cycles=<n>      default 100
+tohost_word=<n>        default 8192
+tail=<n>               cycles to keep running after tohost, default 50000
+sig_words=<n>         words of main memory to dump, default 0x20000
+sig_dump=<file>       write the memory dump here
```

Keep the default `+tail`: the dump is taken after those extra cycles so that write-back caches
have flushed their dirty lines to main memory.

## Bench cases

```bash
RISCV_GCC=riscv64-unknown-elf-gcc flows/scripts/run_boom_bench_case.sh --bench coremark --with-golden
```

`flows/scripts/run_boom_bench_case.sh --bench <dhrystone|coremark|mm|multiply|qsort|median>` runs
the `workload/benchmarks` image `run_rocket_bench_case.sh` builds for the same case on the
pyCircuit C++ and pyCircuit Verilog models; `--with-golden` adds the golden model. The image
needs `RISCV_GCC`. Every backend gets the wall-clock budget `PYC_CASE_BUDGET_MS` and prints an
`AUTO_PERF_RESULT` line; a run that does not finish in time reports the cycles it reached
(`completed: false`).

The bench programs end by jumping to a halt address. The drivers end a run at the first
instruction fetch of that address, which they see on the memory read channel of the harness
(0x80007F00 passes, 0x80007E00 fails). Dhrystone does not jump there: `tools/bench_image.py`
moves its verdict store into main memory and turns its `ebreak` into a jump to the passing
halt address.

## Requirements

- **fir2pyc**: the image loaders assume the byte lanes of the AXI4RAM are named by vector index
  (`mem_1` = `data[7:0]`). That naming and the BOOM clock/reset lowering come from
  CISArch/fir2pyc PR #61. `build_boom.sh` takes the fir2pyc checkout from `FIR2PYC_DIR`,
  then `flows/fir2pyc` when it contains the change, and otherwise fetches the revision
  pinned in `spec.json` into `.pycircuit_out/boom/fir2pyc`.
- **pycc**: the generated models expose `eval()`, `tick_sample()` and `tick_commit()`, and the
  drivers advance one cycle with `tick_sample` / `tick_commit` on both levels of the clock wire.
  A pycc whose models expose `step()` counts every `tick_sample()` as a rising edge; with such a
  pycc advance the clock with `dut.step()` once per cycle instead, as
  `designs/rocket/tools/driver_bench.cpp` does.
- `pycc --logic-depth` is 1024 for this design: the deepest combinational cone is 277 levels and
  the default limit is 32. The flag only lifts the guard; nothing is retimed (WNS 747 / TNS 0).

Wall times on a 32-core machine: golden about 1.5 min; `fir2pyc emit` about 5.5 min, `pycc
--emit=cpp` about 45 s, `g++ -O1` of the single translation unit about 29 min; pycc Verilog and
Verilator about 3 min. The C++ model runs at about 0.5 kcycles/s. The C++ driver includes the
generated model, so every driver change recompiles that unit.

## Legacy Dhrystone harness

`tools/driver_boom_dhry.cpp`, `tools/pack_hex.py`, `tb/tb_boom_dhry.v` and
`programs/dhrystone*.img` belong to the earlier single-program harness for the hierarchical
model with a tohost at 0x1000. Its one-shot entry was removed and its toolchain notes and the
CSR diagnosis are kept in `docs/baselines/boom.md`.

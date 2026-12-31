# boom baseline

## Summary

Imported BOOM: the BOOM v4 sources of `riscv-boom/riscv-boom` at 075c6a95c6, elaborated
as `BoomTrimHarness` with `MediumBoomTrimConfig` (`designs/boom/scala`) against
rocket-chip ece7b9ad5, Chisel 6.7.0 and Scala 2.13.12, then stripped of the printf /
assert statements. `make boom-fir` (`flows/scripts/build_boom_fir.sh`) writes the stripped
FIRRTL to `.pycircuit_out/boom/fir/` and checks its sha256 against `designs/boom/spec.json`
(`1502b71c9f029079…`); `BOOM_FIR` names a prebuilt file instead. The build scripts take
that file and produce three models that run the RV64 bench cases of `workload/benchmarks`,
the same images the Rocket bench cases run:

| Model | Pipeline | Driver |
| --- | --- | --- |
| Golden | `firtool` → SystemVerilog → Verilator | `designs/boom/tools/gold_run.cpp` |
| pyCircuit C++ | `fir2pyc` → pyc MLIR → `pycc --emit=cpp` → `g++ -O1` | `designs/boom/tools/soc_run.cpp` |
| pyCircuit Verilog | the same MLIR → `pycc --emit=verilog` → Verilator | `designs/boom/tools/dut_verilog_run.cpp` |

The pyCircuit Verilog model shares the fir2pyc lowering with the C++ model but
not the C++ backend, so it separates a lowering problem from a C++ emission
problem.

The numbers below were measured before the sources were pinned, on a FIRRTL with
sha256 `5845cfb751ee…`. That file is the same elaboration from paths under the
author's home directory: the two FIRRTL files are equal once the `@[...]` source
locations are dropped, and both emit the same pyc MLIR (`0d82f4f119bf…`), so the
models built from them are identical.

## Pipeline

`flows/scripts/build_boom.sh` builds the C++ model in four stages:

1. **fir2pyc emit** — `.fir` to pyc textual MLIR, hierarchical (no `--flatten`),
   written as one `BoomTrimHarness.mlir`.
2. **instance result-type check** — `designs/boom/tools/check_instance_result_types.py`
   compares every `pyc.instance` result type with its callee's signature; pycc
   rejects a mismatch only after its minute-long parse of the MLIR.
3. **pycc** — `--emit=cpp --logic-depth 1024` to a single translation unit
   `BoomTrimHarness_gen.cpp`. The hierarchy is kept, so the driver reaches the
   memory through `mem__inst->srams__inst` and the core's sub-modules by name.
4. **g++** — `-O1 -std=c++17 -DPYC_DISABLE_INSTANCE_EVAL_CACHE` over `soc_run.cpp`, which
   includes the generated file.

`flows/scripts/build_boom_gold.sh` runs firtool (`--format=fir --split-verilog
-O=debug`), writes the `SocTop.sv` wrapper with `gen_gold_tb.py` and builds
`gold_run`. `flows/scripts/build_boom_verilog.sh` emits Verilog from the same
MLIR, writes its wrapper with `gen_dut_verilog_tb.py` and builds
`dut_verilog_run`.

The C++ model needs `--logic-depth 1024`: the deepest combinational cone is 277
levels against a default limit of 32. The flag only lifts the guard; nothing is
retimed (WNS 747 / TNS 0).

## Entry points

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit   # pycc, runtime headers, runtime/verilog
export FIRTOOL=/path/to/firtool-1.62.0/bin/firtool

make boom-gold        # flows/scripts/build_boom_gold.sh
make boom-build       # flows/scripts/build_boom.sh  (FIR2PYC_DIR selects the fir2pyc checkout)
make boom-verilog     # flows/scripts/build_boom_verilog.sh

RISCV_GCC=riscv64-unknown-elf-gcc \
  flows/scripts/run_boom_bench_case.sh --bench coremark --with-golden
```

`run_boom_bench_case.sh` builds the `workload/benchmarks` image of the case, adapts it with
`designs/boom/tools/bench_image.py` and runs it on the pyCircuit C++ and pyCircuit Verilog
models, with `--with-golden` also on the golden model. Every backend runs under the
wall-clock budget `PYC_CASE_BUDGET_MS` and prints an `AUTO_PERF_RESULT` line; a run that does
not finish in time reports the cycles it reached (`completed: false`). A driver exits 0 on pass,
2 when the program failed, 3 on timeout or budget and 4 on a usage error; its `RESULT:` line
carries the cycles from reset release to the verdict. The plusargs are listed in
`designs/boom/README.md`.

## Verification

Toolchain: pycc from pyCircuit 797a6e9d (LLVM 19.1.7), fir2pyc with
CISArch/fir2pyc PR #61, firtool 1.62.0, Verilator 5.050; one process per model.
The images are the default bench images (`workload/benchmarks`, CoreMark 4
iterations, mm 24x24x4).

Golden and pyCircuit Verilog agree on the six bench cases: the same cycle count from
reset release to the fetch of the halt address and the pass verdict. The cycles are the same with fir2pyc PR #61 and a current pycc.

| Case | Cycles to halt | Golden | pyCircuit Verilog |
| --- | ---: | --- | --- |
| dhrystone | 260,133 | pass | pass |
| coremark | 1,017,553 | pass | pass |
| mm | 312,887 | pass | pass |
| multiply | 149,251 | pass | pass |
| qsort | 246,703 | pass | pass |
| median | 67,441 | pass | pass |

Wall time for the six cases: golden 49 s, pyCircuit Verilog 81 s. Build time:
golden about 1 min; pycc Verilog and Verilator 2 min 45 s.

Build time of the C++ model with pycc from pyCircuit 797a6e9d: `build_boom.sh` 35 min 30 s end to
end (`fir2pyc emit` 5.5 min, `g++ -O1` about 29 min). With a pycc from a current dev the
emit alone takes about 13 minutes and `g++ -O1` about 15 minutes.

The pyCircuit C++ model (`g++ -O1`, about 0.2 kcycles/s) is about two hundred times slower
than the Verilator models, so with the default budget the bench cases report the cycles
reached when the budget runs out (`completed: false`). Run to completion with a larger
budget, the C++ model passes the five cases of the table above at the cycle counts of the
Verilator models. CoreMark was not run to completion on the C++ model.

`PYC_DISABLE_INSTANCE_EVAL_CACHE` is required for qsort. With the instance eval cache of
the generated C++ (the default), qsort passes at 245,447 cycles against 246,703 on the
Verilator models and the pycc Verilog model: the trace of the valid memory read requests
(`+artrace`) agrees up to the 109th request, then the golden model reads 0x8000a1c0 again
at cycle 6363 and makes eight more requests in total. The first difference is in the replay
queue of one MSHR at cycle 4213: after a dequeue the queue's `ioempty` and dequeue-ready
outputs lag its registers by one cycle, so a load is answered twice and the random replacement of the
D-cache (which advances on every MSHR allocation) runs out of phase with the golden model.
The same cycle count comes from the C++ model built with pycc 797a6e9d; with the cache
disabled the read request trace matches the golden model and qsort passes at 246,703 cycles.

## Requirements

- **fir2pyc** with CISArch/fir2pyc PR #61. The drivers load the image into the
  AXI4RAM byte lanes assuming `mem_1` holds `data[7:0]`; fir2pyc before that
  change named the lanes in emission order (MSB lane first) and the image came out
  byte-swapped. `build_boom.sh` takes the checkout from `FIR2PYC_DIR`, then
  `flows/fir2pyc` when it contains the change, and otherwise fetches the revision
  pinned in `designs/boom/spec.json` into `.pycircuit_out/boom/fir2pyc`. The
  submodule points at the fir2pyc that keeps the storage-op names of a module
  unique (CISArch/fir2pyc PR #62; main at 682c22c names the unused write-only op
  and the read op of a `DCacheDataArray` lane alike, which pycc rejects with
  `PYC944 duplicate memory name in module`). With it `mem_1` is the low byte of
  a word, so `designs/rocket/tools/driver_bench.cpp` and `tb_rocket_bench.cpp`
  index the byte lanes by their offset in the word. The six Rocket bench cases
  pass on both backends with the cycles measured before the change.
- **pycc surface**: the pyCircuit C++ driver advances a cycle with one `dut.step()`, the
  cycle the generated models expose, as `designs/rocket/tools/driver_bench.cpp` does.
  Every `tick_sample()` counts as a rising edge, so the two-level `tick_sample` /
  `tick_commit` stepping of older models runs two cycles per iteration here.

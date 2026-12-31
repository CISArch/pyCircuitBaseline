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
4. **g++** — `-O1 -std=c++17` over `soc_run.cpp`, which includes the generated file.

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
emit alone takes about 13 minutes.

The pyCircuit C++ model (`g++ -O1`, about 0.5 kcycles/s, 2.2 GB resident) is about a
hundred times slower than the Verilator models, so the bench cases report the cycles
reached within the budget (`completed: false`).

## Requirements

- **fir2pyc** with CISArch/fir2pyc PR #61. The drivers load the image into the
  AXI4RAM byte lanes assuming `mem_1` holds `data[7:0]`; fir2pyc before that
  change named the lanes in emission order (MSB lane first) and the image came out
  byte-swapped. `build_boom.sh` takes the checkout from `FIR2PYC_DIR`, then
  `flows/fir2pyc` when it contains the change, and otherwise fetches the revision
  pinned in `designs/boom/spec.json` into `.pycircuit_out/boom/fir2pyc`. The
  submodule is not moved to PR #61 here: the same change renames the Rocket
  AXI4RAM lanes, and `designs/rocket/tools/driver_bench.cpp` and
  `tb_rocket_bench.cpp` map `mem_1` to the MSB lane, so moving it needs those
  two drivers adapted and the Rocket bench re-run.
- **pycc surface**: the drivers advance a cycle with `tick_sample()` and
  `tick_commit()` on both levels of the clock wire. A pycc whose models expose
  `step()` counts every `tick_sample()` as a rising edge; with it, advance the
  clock with `dut.step()` once per cycle as `designs/rocket/tools/driver_bench.cpp`
  does.

## Legacy Dhrystone harness

The files `designs/boom/tools/driver_boom_dhry.cpp`, `tb/tb_boom_dhry.v` and
`programs/dhrystone*.img` belong to the earlier single-program harness for a
hierarchical model whose `tohost` sits at 0x1000. Its one-shot entry
(`run_boom_dhry.sh`) was removed together with the toolchain it depended on;
the records below are kept for reference. They describe that harness on its own
toolchain: with the flow above, the `dhrystone` bench case runs to completion on
all three models (see the table above).

Toolchain ruling: the only all-green pycc for this design is the
`pyCircuit-ext-module-v2/build/bin` tree (ext-module feature branch; its
uncommitted fixes are frozen as the reference patch
`designs/boom/patches/boom-v2-wake-graph-holes.patch`). The patch adds wake
edges for implicit external SSA captures in `CombDepGraph.cpp` and disables
`runRetimePipelines` in `StateOptimizePass.cpp`. It no longer applies cleanly
to the ext-module tip (`git apply --check` fails at `StateOptimizePass.cpp:51`
on 2402f5c5, checked 2026-12-25) and has to be merged by hand. The dev-tree
toolchain rejects the pass pipeline (evidence in `designs/boom/out/BUILD_LOG.md`).

Known product pitfalls (both handled inside `run_boom_dhry.sh`):

- The generated `CLINTClockSinkDomain` declares a port wire `tick` that
  collides with the emitted `tick()` alias method. The script applies an
  idempotent in-place rename of that alias to `pyc_tick()` (2 lines) after
  emit; a regenerated cpp always needs the same patch.
- Includes: only `-I <v2>/runtime` (single root). The install-tree headers
  ship an older template-based `pyc_state_loop.hpp` that does not match the
  generated code, and the checked-in `libpyc4_runtime.a` is a stub, so
  `pyc_runtime.cpp` is co-compiled instead of linked.

### Diagnosis status

**Verified working** (Verilog model, `pycc --emit=verilog`, netlist built from
this fir; probes sample the model's internal ports):

| Program | Shape | Result |
|---|---|---|
| `t3` | 40 x 32-bit `addi` + self-loop | PC steps 8 (2 commits/cycle), 182 commits @1500 cycles |
| `c1` | 60 x compressed `c.addi` + self-loop | slot0 PC 0x00/0x04/..., slot1 PC 0x02/0x06/... (2-byte stride) |
| `c2` | 200 x compressed (crosses 6+ cache lines) | runs past 0x800000dc, correct |
| `m2` | compressed + 32-bit mixed | PC alternates +2/+4 exactly, correct |

So front-end fetch, RVC expansion, dual-slot commit packing, cache-line crossing,
and mixed instruction widths all behave correctly.

**Blocking divergence** — any CSR instruction deadlocks the pipeline:

- `csrrwi x0, mstatus, 2`, `csrrw`, `csrrs` (read-only) and `csrrwi x0, mtvec, 0`
  all behave identically: the instruction commits once, then the machine stops.
- Root cause chain, measured cycle by cycle on a minimal image:
  the CSR write legitimately carries `flush_on_commit=1` (decode.scala:533);
  the ROB therefore raises `io.flush.valid` at the commit cycle, and the
  core registers it into `io.ifu.redirect.val`/`_flush` one cycle later
  (core.scala:427-429), computing `redirect_pc = FTQ_head_pc + pc_lob + width`
  (core.scala:442-445).
- The golden (firtool) netlist redirects to `0x8000000c` for the same image;
  this model redirects to `0x00000004`, because the FTQ read response used that
  cycle is 0. The FTQ read index at that cycle is `0` here vs `2` in the golden.
- Everything else in the two runs is identical (flush cycle, redirect cycle,
  index sequence on every other cycle), so the divergence is a single-cycle
  value of the core-level `arb_ftq_reqs` aggregation.

Consequence: Dhrystone's startup writes `mstatus`, so it stops after 17 commits
at `0x80000040` instead of running to completion.

**Reference behaviour** (firtool netlist, same image): `done=1`, 142934 cycles,
halt at `0x80001634`.

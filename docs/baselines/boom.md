# boom baseline

## Summary

Imported BOOM: the BOOM v4 sources of `riscv-boom/riscv-boom` at 075c6a95c6, elaborated
as `BoomTrimHarness` with `MediumBoomTrimConfig` (`designs/boom/scala`) against
rocket-chip ece7b9ad5, Chisel 6.7.0 and Scala 2.13.12, then stripped of the printf /
assert statements. `make boom-fir` (`flows/scripts/build_boom_fir.sh`) writes the stripped
FIRRTL to `.pycircuit_out/boom/fir/` and checks its sha256 against `designs/boom/spec.json`
(`1502b71c9f029079…`); `BOOM_FIR` names a prebuilt file instead. The build scripts take
that file and produce three models that run the same bare-metal program suite
(`designs/boom/programs/soc/`, 13 images, `tohost` at 0x80010000):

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

B=.pycircuit_out/boom; P=designs/boom/programs/soc
$B/soc_run +memhex=$P/b_multiply.hex
flows/scripts/run_boom_suite.sh $B/gold/gold_run results/gold '+sig_dump=sig/gold_{}.sig'
flows/scripts/compare_boom_results.sh results/gold results/dut sig/dut
```

Every driver exits 0 on pass (`tohost == 1`), 2 when the program failed, 3 on
timeout and 4 on a usage error; its `RESULT:` line carries the cycles from reset
release to `tohost` and the number of non-zero main-memory words. Usage, plusargs
and the suite runner are described in `designs/boom/README.md`.

## Verification

Toolchain: pycc from pyCircuit 797a6e9d (LLVM 19.1.7), fir2pyc with
CISArch/fir2pyc PR #59, firtool 1.62.0, Verilator 5.050; one process per model.

Golden and pyCircuit Verilog agree on all 13 programs: the same cycle count from
reset release to `tohost`, the same number of non-zero memory words and a
byte-identical dump of the first 1 MB of main memory.

| Program | Cycles to tohost | Non-zero words |
| --- | ---: | ---: |
| t_smoke | 7,891 | 33 |
| t_alu | 715,097 | 347 |
| t_mem | 1,145,289 | 5,266 |
| b_towers | 6,982 | 210 |
| b_multiply | 14,417 | 270 |
| b_median | 17,841 | 674 |
| b_vvadd | 22,123 | 668 |
| b_qsort | 267,222 | 2,168 |
| b_rsort | 131,362 | 3,461 |
| b_memcpy | 70,234 | 4,079 |
| b_matmul | 25,214 | 586 |
| b_dhrystone | 232,449 | 513 |
| b_coremark | 2,914,553 | 1,715 |

Wall time for the whole suite: golden 2 min 09 s, pyCircuit Verilog 3 min 26 s.
Build time: golden 1 min 26 s; pycc Verilog and Verilator 2 min 49 s.

Build time of the C++ model: `build_boom.sh` 35 min 30 s end to end (`fir2pyc emit` 5.5 min,
`g++ -O1` about 29 min).

The pyCircuit C++ model (`g++ -O1`, 0.4 to 0.6 kcycles/s, 2.2 GB resident) was run on ten
programs: t_smoke, b_towers, b_multiply, b_median, b_vvadd, b_matmul, b_memcpy, b_rsort, b_qsort
and b_dhrystone. Each program reached `tohost == 1` with the cycles and the non-zero word count
of the table, and the memory dumps of the seven programs from b_median to b_dhrystone are
byte-identical to the golden ones. t_alu, t_mem and b_coremark (0.7M to 2.9M cycles) were not
run on the C++ model.

## Requirements

- **fir2pyc** with CISArch/fir2pyc PR #59. The drivers load the image into the
  AXI4RAM byte lanes assuming `mem_1` holds `data[7:0]`; fir2pyc before that
  change named the lanes in emission order (MSB lane first) and the image came out
  byte-swapped. `build_boom.sh` reads the checkout from `FIR2PYC_DIR` (default
  `flows/fir2pyc`) and stops when that fir2pyc lacks the change. The submodule
  is not moved to PR #59 here: the same change renames the Rocket AXI4RAM lanes,
  and `designs/rocket/tools/driver_bench.cpp` and `tb_rocket_bench.cpp` map
  `mem_1` to the MSB lane, so moving it needs those two drivers adapted and the
  Rocket bench re-run.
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
toolchain: with the flow above, `b_dhrystone` runs to completion on all three models
(see the table above).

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

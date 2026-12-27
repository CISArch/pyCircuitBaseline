# boom baseline

## Summary

Imported BOOM: boom-template v4 `MediumBoomTrimConfig`, elaborated as
`BoomTrimHarness` (zhangzijie Boom-pyc elaboration, printf/assert stripped
via `strip_fir.py`); the stripped FIRRTL is checked in at
`designs/boom/generated-fir/BoomTrimHarness.stripped.fir` and imported into
pyCircuit MLIR with fir2pyc. Pipeline (four steps, driven by
`flows/scripts/run_boom_dhry.sh`):

1. **fir2pyc emit** — `.fir` to pyc MLIR, deliberately *without*
   `--stub-oversized-mems`, so the AXI4RAM maps to real `pyc.byte_mem`
   (8 lanes x 32Mi bytes per lane; a stubbed memory would read 0 and never
   boot).
2. **pycc** — `--emit=cpp --flatten --logic-depth 1024` (plus
   `--state-loop=false`, the flow default) to a single-TU generated C++
   file; `--flatten` inlines all module instances so storage and port
   symbols sit directly on the top struct.
3. **g++** — `-O1/-O3 -std=c++20 -ftemplate-depth=4096 -I <v2>/runtime`,
   co-compiling `<v2>/runtime/cpp/pyc_runtime.cpp` (the runtime is
   header-only; no `libpyc4_runtime.a` is linked).
4. **run** — `designs/boom/tools/driver_boom_dhry.cpp` loads
   `programs/dhrystone.img`, drives the two-phase clock and polls tohost
   at 0x1000; exit 0 = PASS.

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

## Suite

| Suite | Result |
|---|---|
| Dhrystone (RV64 bare-metal image, tohost@0x1000 verdict) | not yet passing — see "Diagnosis status" |

cycles / wall / cycles-per-s to be filled from the first passing `boom_sim`
run (default `STATE_LOOP_FLAG=--state-loop=false` variant).

## Implementation notes

- Design source: boom-template v4 `MediumBoomTrimConfig`, top
  `BoomTrimHarness` (569+ modules, 52MB stripped FIRRTL).
- Memory map: the Dhrystone image sits flat at physical 0x80000000 across
  the 8-lane AXI4RAM (`dut.mem->srams->AXI4RAM_mem_1..8`, each
  `pyc_byte_mem<25, 8, 33554432>`); physical byte P lives in lane `P&7` at
  word index `P>>3` (all lanes share one read-address wire); tohost at
  +0x1000.
- Driver protocol: poke the image before release, 20-cycle reset, then each
  cycle = `comb, clock=1, tick, commit, clock=0, tick, commit` (the
  generated per-module `_pyc_clk_prev` edge detection requires both clock
  phases to be driven); tohost polled every 1000 cycles, liveness probe on
  the instruction-fetch AR channel (`iomem_arvalid`/`iomem_araddr`), 200M
  cycle cap; `(tohost&1) && code==0` gives PASS (exit 0).
- state-loop ON vs OFF compile cost (numbers from
  `designs/boom/out/BUILD_LOG.md`): pycc itself is ~40s either way
  (`--emit=none` ~37s; `--emit=cpp` ~40-42s). ON emits 195MB / 3,497,968
  lines but g++ had not finished -O1 at 45+ min (killed at 46 min); OFF
  (`--state-loop=false`, per-object lowering) emits a larger source (246MB /
  4,406,908 lines) with shallower templates and is the flow default.

## Entry points

- `flows/scripts/run_boom_dhry.sh` — one-shot flow; env: `PYCC` (default
  `<workspace>/pyCircuit-ext-module-v2/build/bin/pycc`), `FIR2PYC_ROOT`
  (default `<workspace>/fir2pyc`), `STATE_LOOP_FLAG` (default
  `--state-loop=false`; set it empty for the ON pipeline). `make boom-dhry`
  wraps it.
- `designs/boom/tools/driver_boom_dhry.cpp` — C++ driver (single-TU build
  over the generated cpp via `BOOM_GEN_INCLUDE`).
- `designs/boom/patches/boom-v2-wake-graph-holes.patch` — pinned toolchain
  patch (see "Toolchain ruling").
- `designs/boom/out/BUILD_LOG.md` — per-step build evidence (timings, RSS,
  header/library rulings).

## Diagnosis status (current)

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

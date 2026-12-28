# designs/boom — BOOM (BoomTrimHarness) via fir2pyc

Imported BOOM core: boom-template v4 `MediumBoomTrimConfig`, elaborated as
`BoomTrimHarness`, stripped of printf/assert, then imported to pyc MLIR with
fir2pyc and lowered by pycc to Verilog / C++.

## Contents

| Path | Role |
|---|---|
| `generated-fir/BoomTrimHarness.stripped.fir` | design source (stripped FIRRTL, ~50 MB) |
| `programs/dhrystone.img` | RV64 bare-metal Dhrystone image (tohost @ 0x1000) |
| `tb/tb_boom_dhry.v` | testbench: preloads the image, releases reset after 20 cycles, halts on PC stability, prints `VERDICT ... tohost=...` |
| `tools/driver_boom_dhry.cpp` | C++ driver for the generated C++ model |
| `patches/boom-v2-wake-graph-holes.patch` | compiler patch frozen from the ext-module-v2 pycc: wake edges for implicit external SSA captures in `CombDepGraph.cpp`, retime disabled in `StateOptimizePass.cpp` (see "Toolchain ruling" in `docs/baselines/boom.md`) |

该设计的一条龙流程脚本（`run_boom_dhry.sh`）已移除，依赖的 ext-module-v2 pycc 不再存在；
工具链裁定与已知问题见 `docs/baselines/boom.md`。

## Model status

The imported Verilog model executes arbitrary RV64GC code correctly (32-bit,
compressed, mixed-width, multi-cache-line), verified with self-made images of
40-200 instructions.

It does **not** yet complete Dhrystone: any CSR instruction (including the
`csrrwi mstatus` in Dhrystone's startup) commits once and then stalls the
pipeline, because the post-commit flush redirect resolves to `0x4` instead of
the instruction after the CSR. The firtool reference netlist completes the same
image in 142934 cycles.

Details, per-cycle evidence and the narrowed root cause (core-level
`arb_ftq_reqs` value at the flush cycle) are in `docs/baselines/boom.md`.


## Verification

Self-made images under `programs/selftest/` exercise the imported model without
needing an ELF toolchain. Each line of a `.hex` file is one 64-bit memory word
holding two 32-bit instruction slots (low half = lower address);
`tools/pack_hex.py <tag> < file.S` produces that packing from assembly with
`clang --target=riscv64 -march=rv64gc`.

| Image | Content | Expected halt PC |
|---|---|---|
| `t3.hex` | 40 x 32-bit `addi x1,x1,1` + self-loop | `0x800000a0` (40 x 4) |
| `c1.hex` | 60 x compressed `c.addi` + self-loop | `0x80000078` (60 x 2) |
| `c2.hex` | 200 x compressed (crosses several cache lines) | probes past `0x800000dc` |
| `m2.hex` | compressed + 32-bit mixed | `0x800000b4` (30 x 6) |
| `tcsr.hex` | 4 x `c.addi`, one CSR write, 4 x `c.addi` | **diverges** (see diagnosis) |
Observed with the checked-in testbench against the imported Verilog model
(`done=1` = PC stable at the self-loop after the last commit):

| Image | VERDICT | halt PC | commits |
|---|---|---|---|
| `t3` | done=1 @ tick 720 | `0x800000a0` | 85 |
| `c1` | done=1 @ tick 688 | `0x80000078` | 95 |
| `m2` | done=1 @ tick 367 | `0x800000b4` | 95 |
| `tcsr` | done=0 @ tick 2500 | `0x80000008` | 3 (CSR divergence) |

The halt PCs match the expected values above exactly.

Run against the imported Verilog model (Verilator):

```
verilator --cc --exe --build -j 4 --top-module tb_Boom -Wno-fatal --timing --main \
  -I <pyc-runtime-verilog> <BoomTrimHarness.v> <plusarg_stub.v> tb/tb_boom_dhry.v \
  -o sim_boom -Mdir obj_boom
./obj_boom/sim_boom +imem=programs/selftest/t3.hex +cycles=2000
```

The imported model reproduces the expected halt PCs for `t3`/`c1`/`c2`/`m2`;
`tcsr` (and Dhrystone, which contains the same CSR write) stops early — the
flush redirect resolves to `0x4` instead of the instruction after the CSR.

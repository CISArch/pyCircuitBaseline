# soc_vn baseline

## Summary

Single-cycle RV64IMA+Zicsr core (von Neumann, flat program/data space) at `designs/rocket/soc_vn.py`, as a
pyCircuit design. Instruction fetch, loads and stores are live memory
requests against two `byte_mem` instances; the debug port loads arbitrary
flat images before release.

## Verification

## C++ model vs Verilator (Dhrystone, RV64 standard-semantics image)

| backend | cycles | verdict | wall | cycles/s |
|---|---|---|---|---|
| generated C++ model | 386,391 | GLOBALS PASS | 0.409 s | ~944,700 |
| Verilator (VerilogEmitter) | 386,391 | GLOBALS PASS | 0.104 s | ~3,699,000 |

Cycle-exact MATCH between the two backends. The generated C++ model runs
at ~0.255x of the Verilator model on this workload (Verilator ~3.9x faster).

Large load (DHRY_RUNS=100000, 38.6M cycles, ~100x the default image):

| backend | cycles | verdict | wall | cycles/s |
|---|---|---|---|---|
| generated C++ model | 38,600,391 | GLOBALS PASS | 30.7 s | ~1,259,400 |
| Verilator (VerilogEmitter) | 38,600,391 | GLOBALS PASS | 7.3 s | ~5,261,500 |

Still cycle-exact MATCH; P/V ~0.24 (Verilator ~4.2x faster). Build with
`-DDHRY_RUNS=100000`; the C++ driver's cycle cap must be raised for long
runs (driver_vn_dhry caps at 3M by default).

Verilator build entry: `designs/rocket/tools/tb_verilator_vn.cpp`
(top-module TestSocVn; same dbg load/run/probe protocol as driver_vn_dhry).
Requires a pycc whose verilog emit works: upstream pycc aborted in
`findPrimitivesDir` (self-referencing path assign, CISArch/pyCircuit #99);
fixed by CISArch/pyCircuit PR #100.

## 2-stage pipelined variant (`soc_vn_pipe`)

`designs/rocket/soc_vn_pipe.py` splits the core into S1 (IF + RF read) /
S2 (EX + MEM + WB) with valid/stall gating: the five pipeline registers
(s2_valid/pc/v1/v2/insn) load only on `issue_en`, so bubble/stall cycles
leave the S2 cone unchanged. Hazards: full EX->IF forwarding (no RAW
stalls; the async dmem read lands in the same cycle, so load-use is
covered by the forward path); branches/jumps/traps resolve in S2 and
squash one fetch slot; AMO holds in S2 across both passes of the
amo_pend micro-op (two cycles, no bubble). State grows 43 -> 48 regs.

Verification: riscv-tests 85 PASS / 0 FAIL / 1 skip on both the C++ and
the Verilator model; Dhrystone GLOBALS PASS on both, cycles cycle-exact.

| workload | base cycles | pipe cycles | base P/V | pipe P/V |
|---|---|---|---|---|
| DHRY_RUNS=1000 | 386,391 | 451,459 | 0.235 | 0.324 |
| DHRY_RUNS=100000 | 38,600,391 | 45,100,459 | 0.234 | 0.318 |

Cycles grow +16.84% (exactly the taken-control count: every taken
branch/jump/trap squashes one fetch slot; AMO and loads cost nothing
extra). P/V (generated-C++ / Verilator cycles/s) recovers +36-38%:
on bubble cycles the change-driven scheduler skips the whole S2 cone,
and the per-cycle scheduling cost of the C++ model drops ~14%, making
the C++ wall time neutral at 100k runs (35.9s vs 35.9s) while Verilator
pays +36% wall for the larger logic.

Entry points: `flows/scripts/run_soc_vn_pipe_dhry.sh` (DHRY_RUNS,
SOC_VN_PIPE_MAX_CYCLES env), `flows/scripts/run_soc_vn_pipe_compliance.sh`,
`flows/scripts/run_soc_vn_pipe_verilator.sh`. The pycc vintage this flow
was verified with cannot resolve the private callee from the wrapper
module alone, so the scripts emit the inner module .pyc for C++ and the
flattened design.pyc for Verilog (`cli build` frontend artifacts only).

## pycc `--flatten` mode comparison (DHRY_RUNS=100000)

pycc dev@f84d0ee + PR #100; C++ via g++ -std=c++17 -O1 (same flow flags),
Verilator 5.050 -O3; median of 3 back-to-back long runs, run-loop-only
timing windows. All 12 runs completed at exactly 38,600,391 cycles with
GLOBALS PASS — cycles are bit-exact across the whole matrix (flatten
changes code structure only).

| config | emit flag | cycles | cycles/s (median) | vs hierarchical |
|---|---|---|---|---|
| hierarchical C++ | (default) | 38,600,391 | 1,239,497 | — |
| flatten C++ | `--flatten` | 38,600,391 | 1,259,689 | +1.63% (3/3 runs ordered) |
| hierarchical Verilator | (default) | 38,600,391 | 5,282,264 | — |
| flatten Verilator | `--flatten` | 38,600,391 | 5,258,568 | -0.45% (noise band) |

P/V (C++ / Verilator): hierarchical 0.235, flatten 0.240 (+2.1%); the gain
is entirely on the C++ side. Flatten is safe on this design (both emits
compile; flattened model keeps the `soc_dmem` member name so the existing
driver diagnostics still compile) but the win is small: the hierarchy here
is one thin wrapper (TestSocVn -> SocVn -> 2x byte_mem), so there is little
per-module dispatch tax to remove — unlike deep-module designs where
flatten pays off much larger. Verilog emit on dev@f84d0ee still requires
PR #100 for both modes.



| Suite | Result |
|---|---|
| riscv-tests rv64ui/rv64um/rv64ua p-series | 85 PASS, 1 skip (fence_i) |
| Dhrystone (standard sext-LUI build) | complete, globals pass |
| Self-checking M/A smoke (20+20 assertions) | PASS |

## Implementation notes

- Machine CSR subset: mtvec/mepc/mcause/mstatus writable, mhartid RO 0,
  others read-0 / write-ignored; ecall/ebreak trap with mepc/mcause; mret.
- Signed/unsigned compare uses the bit63-flip trick; W-shift results are
  sext64-extended; JALR target is `(rs1+imm)&~1` and links pc+4; SC returns
  0 on success per spec; stores clear the LR reservation.
- AMO is a two-cycle micro-op (read old value + latch, then drain through
  the memory write port) so the async read output never feeds the same
  instance's write port combinationally.

## Entry points

- `flows/scripts/run_soc_vn_compliance.sh` — riscv-tests compliance
  (`RISCV_TESTS_DIR` must point at a riscv-tests checkout with `env`
  submodule; `RISCV_GCC` for the cross toolchain).
- `flows/scripts/run_soc_vn_dhrystone.sh` — build the Dhrystone image from
  `programs/dhrystone/` and run the benchmark.
- `flows/scripts/run_soc_vn_pipe_{dhry,compliance,verilator}.sh` — the same
  three flows for the `soc_vn_pipe` pipelined variant.
- `designs/soc_vn/tools/` — C++ drivers (compiled against the
  generated model).

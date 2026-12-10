# soc_vn baseline

## Summary

Single-cycle RV64IMA+Zicsr core (von Neumann, flat program/data space) at `designs/rocket_hand/soc_vn.py`, as a
pyCircuit design. Instruction fetch, loads and stores are live memory
requests against two `async_mem` instances; the debug port loads arbitrary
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

Verilator build entry: `designs/rocket_hand/tools/tb_verilator_vn.cpp`
(top-module TestSocVn; same dbg load/run/probe protocol as driver_vn_dhry).
Requires a pycc whose verilog emit works: upstream pycc aborted in
`findPrimitivesDir` (self-referencing path assign, CISArch/pyCircuit #99);
fixed by CISArch/pyCircuit PR #100.

## 2-stage pipelined variant (`soc_vn_pipe`)

`designs/rocket_hand/soc_vn_pipe.py` splits the core into S1 (IF + RF read) /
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

### Zero-bubble branch variant (`soc_vn_pipe` round 2)

Branch resolution moves from S2 to S1: the S1 stage already reads the RF
through the EX->IF forward path, so `soc_vn_pipe.py` adds the b_taken
comparators (eq/ne/slt/sltu on forwarded operands), the B/J/I immediate
decoders, and a combinational redirect of `pc` in the same fetch cycle.
The branch instruction itself flows into S2 as a no-op (the jal/jalr
link write-back stays in S2); S2 redirect remains only for traps/mret
(one squashed slot); the S1 redirect is suppressed on the AMO first
pass so the held successor refetches on the drain pass. State stays at
48 regs (all added logic is combinational). Operands of an S1 branch are
either retired (RF) or the current S2 write-back (the forward covers
load-use and jalr links as well), so no stalls exist by construction.

Verification: riscv-tests 85 PASS / 0 FAIL / 1 skip on both backends;
Dhrystone GLOBALS PASS on both; cycles are bit-exact across backends at
both scales and equal base+1 (386,392 / 38,600,392) — the single +1 is
the trap/mret squash slot, every taken branch/jal/jalr recovered.

| workload | base cycles | pipe-v1 | pipe-v2 | base P/V | v1 P/V | v2 P/V |
|---|---|---|---|---|---|---|
| DHRY_RUNS=1000 | 386,391 | 451,459 | 386,392 | 0.237 | 0.327 | 0.243 |
| DHRY_RUNS=100000 | 38,600,391 | 45,100,459 | 38,600,392 | 0.239 | 0.321 | 0.238 |

(same-window medians of 3 runs, run-loop timing.) Cycles drop -14.4%
vs round 1, back to base+1, but P/V gives back ~26% of the round-1
ratio and lands at base level: the round-1 P/V gain came exactly from
the taken-control squash-slot sparsity, and recovering the bubbles
removes that sparsity by the same action. The deeper S1 cone (compare +
immediate decode feeding the redirect->pc mux) is mild: +4.1% C++ /
-4.0% Verilator per-cycle cost vs base. Net wall time at 100k runs:
C++ 30.7s (base) / 30.9s (v1) / 32.1s (v2) — the IPC optimization loses
on the change-driven backend — while Verilator improves to 7.64s from
v1's 9.92s.

Round 3 (load-delay stall, sync-read dmem timing): loads take the data
from a registered read output one cycle later; each load stalls exactly
one cycle (pc/issue hold, S1 redirect and write-back suppressed on the
first pass) and AMO keeps the async read path. State grows 48 -> 50
regs (`ld_data`, `ld_pend`). riscv-tests 85/0/1 on both backends;
Dhrystone GLOBALS PASS with bit-exact cycles 463,462 / 46,300,462 =
base + 1 per executed load (~19.9% dynamic load share). Same-window
medians:

| workload | base cycles | pipe-v3 | base P/V | v3 P/V | C++ wall | VL wall |
|---|---|---|---|---|---|---|
| DHRY_RUNS=1000 | 386,391 | 463,462 | 0.237 | 0.277 | 0.35s | 0.10s |
| DHRY_RUNS=100000 | 38,600,391 | 46,300,462 | 0.239 | 0.273 | 34.7s | 9.45s |

The stall axis independently lifts P/V (+14.6% vs v2/base) and C++
throughput reaches the four-point high (1.336M cyc/s, +6.4% vs base),
but cycles +19.9% outweigh the sparsity gain: wall time worsens on both
backends (C++ +8.1%, Verilator +23.7% vs v2). Sparsity yield: the
squash axis trades ~2.1% P/V per +1% cycles, the stall axis ~0.72% —
the chirality law holds at the wall level across both sparse axes.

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
is one thin wrapper (TestSocVn -> SocVn -> 2x async_mem), so there is little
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

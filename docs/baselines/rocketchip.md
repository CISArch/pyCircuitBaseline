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
- `designs/soc_vn/tools/` — C++ drivers (compiled against the
  generated model).

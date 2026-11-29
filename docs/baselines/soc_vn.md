# soc_vn baseline

## Summary

Single-cycle RV64IMA+Zicsr core (von Neumann, flat program/data space) at `designs/rocket/soc_vn.py`, as a
pyCircuit design. Instruction fetch, loads and stores are live memory
requests against two `byte_mem` instances; the debug port loads arbitrary
flat images before release.

## Verification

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
- `designs/baselines/soc_vn/tools/` — C++ drivers (compiled against the
  generated model).

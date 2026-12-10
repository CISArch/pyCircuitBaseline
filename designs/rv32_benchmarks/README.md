# RV32IMC bare-metal benchmarks

Five self-checking benchmark images for the pyCircuit RISC-V baselines
(ibex_small / ibex_maxperf / cv32e40p). Targets are RV32IMC_Zicsr, no FPU,
no A extension, no OS, no libc. Each image runs on the existing C++/Verilator
testbenches and reports its own verdict through the harness signature.

## Layout

```
common/start.S      entry: sp=__stack_top, call main, signature store, ebreak
common/link.ld      text at 0, data/bss at 0x10000, stack 0x80000..0xF0000
common/runtime.c    memcpy/memmove/memset/memcmp/strlen/strcmp/strcpy
common/util.h       riscv-tests verify() + no-op setStats()
coremark/           CoreMark 1.0 + bare-metal core_portme.{c,h}
riscv_tests/mm/     scalar integer matrix multiply (local implementation)
riscv_tests/multiply/  riscv-tests software multiply kernel + dataset
riscv_tests/qsort/     riscv-tests quicksort + dataset
riscv_tests/median/    riscv-tests median filter + dataset
build_bench.sh      image builder
LICENSE.riscv-tests BSD-3-Clause (Regents of the University of California)
coremark/LICENSE.md CoreMark acceptable-use agreement
```

Build output is written to `build/` (ignored by git).

## ABI

`_start` sets `sp = __stack_top = 0xF0000`, calls `main`, then:

* `a0 == 0` -> store 42 at 0x404;
* otherwise -> store -1 at 0x404;
* `ebreak` (architectural trap cause 3).

The testbench checks 0x404 and the trap cause, so a passing image only needs
to return 0 from `main` after its own verification succeeded. 0x408 is left
untouched (the testbench writes `--iterations N` there).

## Build

From the repository root (works from any cwd):

```bash
bash designs/rv32_benchmarks/build_bench.sh --bench all
bash designs/rv32_benchmarks/build_bench.sh --bench coremark --iterations 10 --out /tmp/img
```

Outputs `<out>/<bench>.elf`, `.bin`, `.memh` (byte-addressed readmemh,
`@00000000`, same format as `designs/ibex_small/tools/bin_to_memh.py`).
Default out dir is `designs/rv32_benchmarks/build`; a relative `--out` is
resolved against the repository root. `--iterations` only affects CoreMark.

Toolchain: `RISCV_GCC` (resolved from PATH, else the Xilinx
`$HOME/Xilinx/2026.2/gnu/riscv/lin/bin/riscv64-unknown-elf-gcc` when present;
`RISCV_OBJCOPY` derived from its directory). Flags:
`-march=rv32imc_zicsr -mabi=ilp32 -O2 -nostdlib -nostartfiles` with
`common/link.ld`. `multiply.c` is compiled separately with `-march=rv32i`
so its shift-add kernel stays software (verified: no `mul` instruction in
`multiply`).

## Run

```bash
g++ -std=c++17 -O2 -I "$TC/include" -I "$M" -I designs/ibex_small/tb \
    designs/ibex_small/tb/tb_cpp.cpp "$M/ibex_small.cpp" \
    "$TC/lib64/libpyc4_runtime.a" -lpthread -o /tmp/tb_ibex

/tmp/tb_ibex --image designs/rv32_benchmarks/build/coremark.memh \
    --no-trace --max-cycles 100000000 --iterations 0
```

`--max-cycles 100000000` covers all five images with >10x headroom.

## Images

Measured on the ibex_small C++ model (gcc 15.3, `-O2`), signature 42,
trap cause 3, `--iterations 0`:

| image | parameters | cycles | commits |
|---|---|---|---|
| coremark | ITERATIONS=10, TOTAL_DATA_SIZE=2000 | 9,158,741 | 2,949,906 |
| mm | N=40, R=4, LCG inputs | 9,381,867 | 2,599,230 |
| multiply | DATA_SIZE=16384 | 9,191,535 | 4,472,872 |
| qsort | DATA_SIZE=8192 | 1,913,481 | 599,000 |
| median | DATA_SIZE=32768, MEDIAN_REPEAT=4 | 4,860,427 | 1,539,509 |

CoreMark uses the 2K performance run (TOTAL_DATA_SIZE=2000 -> 666 bytes per
algorithm, seedcrc 0x18f2, known list/matrix/state CRCs for id 3), so a CRC
mismatch makes `main` return nonzero. `--iterations N` overrides ITERATIONS
at build time (~915k cycles per iteration).

`mm` accepts `-DMM_N`/`-DMM_R` overrides (N=48, R=4 measures 16,125,867
cycles; N=32, R=4 about 4.8M). `median` accepts `-DMEDIAN_REPEAT`.

## Provenance and adaptations

CoreMark 1.0 (EEMBC, Apache-2.0): `core_main.c`, `core_list_join.c`,
`core_matrix.c`, `core_state.c`, `core_util.c`, `coremark.h`,
`core_portme.h` are vendored from the upstream `coremark` tree;
`core_portme.c` is rewritten for this platform. Port settings:
`HAS_FLOAT=0`, `HAS_TIME_H=0`, `USE_CLOCK=0`, `HAS_STDIO=0`,
`HAS_PRINTF=0`, `PERFORMANCE_RUN=1` (via TOTAL_DATA_SIZE), `MEM_STATIC`,
`SEED_METHOD=SEED_VOLATILE`, `ITERATIONS` compile-time. `get_time()`
returns a fixed 10 s tick so CoreMark's "must run at least 10 s" check does
not flag the run; `ee_printf` is a no-op. One line in `core_main.c` was
changed to return nonzero when validation fails (upstream always returns 0).
`ee_size_t` needs `<stddef.h>`, added to `core_portme.h`. CoreMark is a
registered trademark of EEMBC; see `coremark/LICENSE.md`.

riscv-tests benchmarks (BSD-3-Clause, `LICENSE.riscv-tests`): `multiply.c`,
`multiply.h`, `multiply_main.c`, `qsort_main.c`, `median.c`, `median.h`,
`median_main.c` are vendored. `util.h` is rewritten without
`<stdatomic.h>`/barriers (no threads), `setStats()` is a no-op and only
`verify()` is kept. Datasets are generated with the upstream scripts:
`multiply_gendata.pl --size 16384 --seed 1`,
`qsort_gendata.pl --size 8192 --seed 1`,
`median_gendata.pl --size 32768 --seed 1`. `median_main.c` repeats the
filter `MEDIAN_REPEAT` times to reach a meaningful simulation length.

`mm` is a local implementation: the upstream riscv-tests mm uses `double`
and pthreads, which this platform cannot run. The port is scalar 32-bit
integer, row-major, `c[i][j] += a[i][k]*b[k][j]` with the k loop outside j,
inputs from a 32-bit LCG in [0,1023], and verification recomputes the product
with the i-j-k (dot product) nest and compares every word, returning the
first mismatching index + 1.

## Constraints

Modeled memory is 1 MiB. Data/bss start at 0x10000 and may not cross 0x80000
(link-time `ASSERT`); the stack occupies 0x80000..0xF0000. Keep new datasets
within 448 KiB of data+bss.

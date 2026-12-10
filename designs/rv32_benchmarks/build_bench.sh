#!/usr/bin/env bash
# Build RV32IMC bare-metal benchmark images (.elf/.bin/.memh).
set -euo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)

BENCH=""
OUT_DIR="$SCRIPT_DIR/build"
ITERATIONS=10

usage() {
  echo "usage: $0 --bench <coremark|mm|multiply|qsort|median|all> [--out DIR] [--iterations N]" >&2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --bench) BENCH="${2:?missing value for --bench}"; shift 2 ;;
    --out) OUT_DIR="${2:?missing value for --out}"; shift 2 ;;
    --iterations) ITERATIONS="${2:?missing value for --iterations}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    -*) echo "unknown option: $1" >&2; usage; exit 2 ;;
    *) BENCH="$1"; shift ;;
  esac
done

if [ -z "$BENCH" ]; then
  BENCH="all"
fi

case "$OUT_DIR" in
  /*) ;;
  *) OUT_DIR="$REPO_ROOT/$OUT_DIR" ;;
esac

if [ -z "${RISCV_GCC:-}" ] && command -v riscv64-unknown-elf-gcc >/dev/null 2>&1; then
  RISCV_GCC="$(command -v riscv64-unknown-elf-gcc)"
elif [ -z "${RISCV_GCC:-}" ] && [ -x "$HOME/Xilinx/2026.2/gnu/riscv/lin/bin/riscv64-unknown-elf-gcc" ]; then
  RISCV_GCC="$HOME/Xilinx/2026.2/gnu/riscv/lin/bin/riscv64-unknown-elf-gcc"
fi
RISCV_GCC="${RISCV_GCC:-riscv64-unknown-elf-gcc}"
TOOL_BIN=$(dirname "$RISCV_GCC")
RISCV_OBJCOPY="${RISCV_OBJCOPY:-$TOOL_BIN/riscv64-unknown-elf-objcopy}"
MEMH_TOOL="$REPO_ROOT/designs/ibex_small/tools/bin_to_memh.py"

if [ ! -x "$RISCV_GCC" ]; then
  echo "error: RISC-V gcc not found: $RISCV_GCC" >&2
  exit 1
fi
if [ ! -x "$RISCV_OBJCOPY" ]; then
  echo "error: RISC-V objcopy not found: $RISCV_OBJCOPY" >&2
  exit 1
fi

ARCH=(-march=rv32imc_zicsr -mabi=ilp32)
CFLAGS=(-O2 -ffreestanding -fno-builtin -nostdlib -nostartfiles
        -fno-strict-aliasing -DNDEBUG
        -I "$SCRIPT_DIR/common"
        -T "$SCRIPT_DIR/common/link.ld")
START="$SCRIPT_DIR/common/start.S"
RUNTIME="$SCRIPT_DIR/common/runtime.c"

mkdir -p "$OUT_DIR"

emit_image() {
  local name="$1"; shift
  "$RISCV_GCC" "${ARCH[@]}" "${CFLAGS[@]}" "$@" -o "$OUT_DIR/$name.elf"
  "$RISCV_OBJCOPY" -O binary "$OUT_DIR/$name.elf" "$OUT_DIR/$name.bin"
  python3 "$MEMH_TOOL" "$OUT_DIR/$name.bin" "$OUT_DIR/$name.memh"
  echo "built $OUT_DIR/$name.memh"
}

build_coremark() {
  emit_image coremark \
    -DITERATIONS="$ITERATIONS" \
    -I "$SCRIPT_DIR/coremark" \
    "$SCRIPT_DIR/coremark/core_main.c" \
    "$SCRIPT_DIR/coremark/core_list_join.c" \
    "$SCRIPT_DIR/coremark/core_matrix.c" \
    "$SCRIPT_DIR/coremark/core_state.c" \
    "$SCRIPT_DIR/coremark/core_util.c" \
    "$SCRIPT_DIR/coremark/core_portme.c" \
    "$START" "$RUNTIME"
}

build_multiply() {
  local tmp="$OUT_DIR/.multiply.o"
  # multiply.c is compiled for RV32I so the shift-add kernel stays software.
  "$RISCV_GCC" -march=rv32i -mabi=ilp32 -O2 -ffreestanding -fno-builtin -c \
    "$SCRIPT_DIR/riscv_tests/multiply/multiply.c" -o "$tmp"
  emit_image multiply \
    -I "$SCRIPT_DIR/common" \
    -I "$SCRIPT_DIR/riscv_tests/multiply" \
    "$SCRIPT_DIR/riscv_tests/multiply/multiply_main.c" \
    "$tmp" "$START" "$RUNTIME"
  rm -f "$tmp"
}

build_qsort() {
  emit_image qsort \
    -I "$SCRIPT_DIR/common" \
    -I "$SCRIPT_DIR/riscv_tests/qsort" \
    "$SCRIPT_DIR/riscv_tests/qsort/qsort_main.c" \
    "$START" "$RUNTIME"
}

build_median() {
  emit_image median \
    -I "$SCRIPT_DIR/common" \
    -I "$SCRIPT_DIR/riscv_tests/median" \
    "$SCRIPT_DIR/riscv_tests/median/median_main.c" \
    "$SCRIPT_DIR/riscv_tests/median/median.c" \
    "$START" "$RUNTIME"
}

build_mm() {
  emit_image mm \
    -I "$SCRIPT_DIR/common" \
    "$SCRIPT_DIR/riscv_tests/mm/mm_main.c" \
    "$START" "$RUNTIME"
}

run_one() {
  case "$1" in
    coremark) build_coremark ;;
    multiply) build_multiply ;;
    qsort) build_qsort ;;
    median) build_median ;;
    mm) build_mm ;;
    *) echo "error: unknown bench: $1" >&2; usage; exit 2 ;;
  esac
}

if [ "$BENCH" = "all" ]; then
  for b in coremark mm multiply qsort median; do
    run_one "$b"
  done
else
  run_one "$BENCH"
fi

#!/usr/bin/env bash
# Run the BOOM bare-metal program suite on one model and collect the RESULT lines.
#
# Usage: run_boom_suite.sh <runner> <outdir> [+plusargs passed to the runner...]
#   A literal {} in a plusarg is replaced by the program name
#   (e.g. +sig_dump=sig/gold_{}.sig).
# Output: <outdir>/<bench>.log and <outdir>/summary.tsv
#         (name, status, cycles_after_reset, total_cycles, nonzero_words,
#         kcycles_per_s, wall_seconds)
# Env: BENCHES  program list (default: the programs that are not debugger-only)
#      TMO      per-program timeout in seconds (default 7200)
set -uo pipefail

source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
set +e

if [[ $# -lt 2 ]]; then
  echo "usage: run_boom_suite.sh <runner> <outdir> [+plusargs...]" >&2
  exit 2
fi
RUN=$1; OUT=$2; shift 2
programs_dir="${PYC_ROOT_DIR}/designs/boom/programs/soc"
mkdir -p "$OUT"
BENCHES=${BENCHES:-"t_smoke t_alu t_mem b_towers b_multiply b_median b_vvadd b_qsort b_rsort b_memcpy b_matmul b_dhrystone b_coremark"}
: > "$OUT/summary.tsv"
for b in $BENCHES; do
  hex="$programs_dir/$b.hex"
  [ -f "$hex" ] || { echo -e "$b\tNO_IMAGE" >> "$OUT/summary.tsv"; continue; }
  # per-program cycle budget: the big ones get more headroom
  case $b in
    b_coremark) MAX=200000000 ;;
    b_dhrystone|b_matmul|b_qsort|b_rsort|b_memcpy) MAX=60000000 ;;
    *) MAX=20000000 ;;
  esac
  start=$(date +%s.%N)
  args=(); for a in "$@"; do args+=("${a//\{\}/$b}"); done
  timeout ${TMO:-7200} "$RUN" +memhex="$hex" +maxcycles=$MAX "${args[@]}" > "$OUT/$b.log" 2>&1
  rc=$?
  end=$(date +%s.%N)
  wall=$(echo "$end - $start" | bc)
  res=$(grep -E '^RESULT:' "$OUT/$b.log" | tail -1)
  if [[ $res == *"PASS —"* ]]; then st=PASS; elif [[ $res == *"FAIL(code)"* ]]; then st=FAIL; elif [[ $res == *TIMEOUT* ]]; then st=TIMEOUT; else st="ERROR(rc=$rc)"; fi
  cyc=$(echo "$res" | sed -n 's/.*— \([0-9]*\) cycles after reset release to tohost, \([0-9]*\) cycles total, \([0-9]*\) words scanned, \([0-9]*\) non-zero, \([0-9.]*\) kcycles\/s.*/\1\t\2\t\4\t\5/p')
  [ -z "$cyc" ] && cyc="-	-	-	-"
  printf "%s\t%s\t%s\t%.1f\n" "$b" "$st" "$cyc" "$wall" >> "$OUT/summary.tsv"
  printf "%-12s %-10s %s\n" "$b" "$st" "$(echo "$cyc" | tr '\t' ' ')"
done

/* Minimal riscv-tests util.h: verify() plus a no-op setStats(). */
#ifndef RV32_BENCH_UTIL_H
#define RV32_BENCH_UTIL_H

#define PREALLOCATE 0

static void setStats(int enable) { (void)enable; }

static int verify(int n, const volatile int *test, const int *ref) {
  int i;
  for (i = 0; i < n / 2 * 2; i += 2) {
    int t0 = test[i], t1 = test[i + 1];
    int v0 = ref[i], v1 = ref[i + 1];
    if (t0 != v0) return i + 1;
    if (t1 != v1) return i + 2;
  }
  if (n % 2 != 0 && test[n - 1] != ref[n - 1]) return n;
  return 0;
}

#endif

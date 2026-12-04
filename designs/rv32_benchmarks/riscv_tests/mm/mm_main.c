/* Scalar integer matrix multiply, self-verified.
 * N=40, R=4 repetitions (override with -DMM_N/-DMM_R); the reference result is recomputed with the
 * transposed loop nest (i-j-k) and compared word by word. */

#ifndef MM_N
#define MM_N 40
#endif
#ifndef MM_R
#define MM_R 4
#endif

#define N MM_N
#define R MM_R

static int A[N][N];
static int B[N][N];
static int C[N][N];
static int V[N][N];

static unsigned lcg_state = 1u;

static int lcg_next(void) {
  lcg_state = lcg_state * 1103515245u + 12345u;
  return (int)((lcg_state >> 16) & 1023u);
}

__attribute__((noinline)) static void mm_kernel(int a[N][N], int b[N][N], int c[N][N]) {
  int i, j, k;
  for (i = 0; i < N; i++)
    for (j = 0; j < N; j++)
      c[i][j] = 0;
  for (i = 0; i < N; i++) {
    for (k = 0; k < N; k++) {
      int aik = a[i][k];
      for (j = 0; j < N; j++)
        c[i][j] += aik * b[k][j];
    }
  }
}

__attribute__((noinline)) static void mm_reference(int a[N][N], int b[N][N], int v[N][N]) {
  int i, j, k;
  for (i = 0; i < N; i++) {
    for (j = 0; j < N; j++) {
      int acc = 0;
      for (k = 0; k < N; k++)
        acc += a[i][k] * b[k][j];
      v[i][j] = acc;
    }
  }
}

int main(void) {
  int i, j, rep, bad;

  for (i = 0; i < N; i++) {
    for (j = 0; j < N; j++) {
      A[i][j] = lcg_next();
      B[i][j] = lcg_next();
    }
  }

  for (rep = 0; rep < R; rep++)
    mm_kernel(A, B, C);

  mm_reference(A, B, V);

  bad = 0;
  for (i = 0; i < N; i++) {
    for (j = 0; j < N; j++) {
      if (C[i][j] != V[i][j]) {
        bad = i * N + j + 1;
        i = N;
        break;
      }
    }
  }
  return bad;
}
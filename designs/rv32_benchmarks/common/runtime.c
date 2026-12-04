/* Freestanding string/memory helpers for the RV32 benchmarks. */

typedef unsigned int size_t_u;

void *memcpy(void *d, const void *s, size_t_u n) {
  unsigned char *dp = (unsigned char *)d;
  const unsigned char *sp = (const unsigned char *)s;
  while (n--) *dp++ = *sp++;
  return d;
}

void *memmove(void *d, const void *s, size_t_u n) {
  unsigned char *dp = (unsigned char *)d;
  const unsigned char *sp = (const unsigned char *)s;
  if (dp <= sp) {
    while (n--) *dp++ = *sp++;
  } else {
    dp += n;
    sp += n;
    while (n--) *--dp = *--sp;
  }
  return d;
}

void *memset(void *d, int c, size_t_u n) {
  unsigned char *dp = (unsigned char *)d;
  while (n--) *dp++ = (unsigned char)c;
  return d;
}

int memcmp(const void *a, const void *b, size_t_u n) {
  const unsigned char *pa = (const unsigned char *)a;
  const unsigned char *pb = (const unsigned char *)b;
  while (n--) {
    if (*pa != *pb) return (int)*pa - (int)*pb;
    pa++;
    pb++;
  }
  return 0;
}

size_t_u strlen(const char *s) {
  const char *p = s;
  while (*p) p++;
  return (size_t_u)(p - s);
}

int strcmp(const char *a, const char *b) {
  while (*a && *a == *b) { a++; b++; }
  return (int)(unsigned char)*a - (int)(unsigned char)*b;
}

char *strcpy(char *d, const char *s) {
  char *p = d;
  while ((*p++ = *s++) != 0) { }
  return d;
}

/* Bare-metal entry: set up stack, run main, publish the harness signature. */
.section .text.init
.globl _start
_start:
  la sp, __stack_top
  call main
  beqz a0, 1f
  li t0, -1
  j 2f
1:
  li t0, 42
2:
  li t1, 0x404
  sw t0, 0(t1)
  ebreak
3:
  j 3b

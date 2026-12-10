/* Bare-metal entry for the soc_vn bench protocol: main returns 0 on pass.
 * The verdict is encoded as the halt address the runner polls. */
.section .text.init
.globl _start
_start:
  la sp, __stack_top
  call main
  beqz a0, 1f
  la t0, __halt_fail
  jr t0
1:
  la t0, __halt_ok
  jr t0
.section .halt_fail
.globl __halt_fail
__halt_fail:
  j __halt_fail
.section .halt_ok
.globl __halt_ok
__halt_ok:
  j __halt_ok

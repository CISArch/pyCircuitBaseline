// Dhrystone boot/trap shim for the HTIF-driven DTM path. The benchmark
// program reports into 0x80007F00 and ends with ebreak; the trap handler turns
// that into the tohost exit word fesvr polls, with fromhost/tohost supplied by
// the link step.
.section .text.init
.globl _start
_start:
la t0, trap_entry
csrw mtvec, t0
la sp, __stack_top
call main
ebreak

.align 2
trap_entry:
li t0, 0x80007F00
lw t1, 28(t0)
li t2, 0xDEAD
bne t1, t2, dhry_fail
li t1, 1
j dhry_exit
dhry_fail:
li t1, 3
dhry_exit:
li t0, 0x8000F000
sw t1, 0(t0)
dhry_hang:
j dhry_hang

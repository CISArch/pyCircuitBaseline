    .section .text.init
    .globl _start
    .option norvc
_start:
    addi    a0, zero, 42
    sw      a0, 0x404(zero)

    # CSRRW x0, cycle, x0 has unconditional write intent.  cycle is a
    # read-only CSR, so this encoding must retire as illegal instruction.
    .word   0xc0001073

    # Reaching here means the core failed to trap.
    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    ebreak

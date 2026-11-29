    .section .text.init
    .globl _start
    .option rvc
_start:
    addi    a0, zero, 42
    sw      a0, 0x404(zero)

    # Reserved c.addi4spn with a zero non-zero immediate.
    .2byte  0x0000

    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    c.ebreak

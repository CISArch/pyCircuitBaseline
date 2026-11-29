    .section .text.init
    .globl _start
    .option rvc
_start:
    # The harness patches 0x408 for both the short equivalence run and the
    # long, trace-free performance trials.
    lw      a2, 0x408(zero)
    bnez    a2, have_count
    addi    a2, zero, 64
have_count:
    c.mv    t1, a2
    addi    s0, zero, 0x7f0
    c.li    s1, 0
    c.li    s2, 23
    c.li    s3, 0

    .balign 4
mix_loop:
    c.addi  s1, 1
    xor     s2, s2, s1
    c.sw    s1, 0(s0)
    c.lw    a0, 0(s0)
    bne     a0, s1, fail
    mul     a1, s1, a0
    add     s3, s3, a1
    c.addi  a2, -1
    c.bnez  a2, mix_loop

    bne     s1, t1, fail
    addi    a0, zero, 42
    sw      a0, 0x404(zero)
    c.ebreak

fail:
    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    c.ebreak

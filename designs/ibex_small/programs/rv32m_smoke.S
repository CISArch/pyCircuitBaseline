    .section .text.init
    .globl _start
    .option norvc
_start:
    # Low and high multiply variants, including mixed signedness.
    addi    t0, zero, -3
    addi    t1, zero, 7
    mul     t2, t0, t1
    addi    t3, zero, -21
    bne     t2, t3, fail

    mulh    t2, t0, t1
    addi    t3, zero, -1
    bne     t2, t3, fail

    mulhsu  t2, t0, t1
    bne     t2, t3, fail

    addi    t0, zero, -1
    addi    t1, zero, 2
    mulhu   t2, t0, t1
    addi    t3, zero, 1
    bne     t2, t3, fail

    # Signed division truncates toward zero; remainder follows the dividend.
    addi    t0, zero, -20
    addi    t1, zero, 3
    div     t2, t0, t1
    addi    t3, zero, -6
    bne     t2, t3, fail
    rem     t2, t0, t1
    addi    t3, zero, -2
    bne     t2, t3, fail

    addi    t0, zero, 20
    divu    t2, t0, t1
    addi    t3, zero, 6
    bne     t2, t3, fail
    remu    t2, t0, t1
    addi    t3, zero, 2
    bne     t2, t3, fail

    # Every divide/remainder encoding gets the Ibex two-cycle zero-divisor path.
    addi    t0, zero, -20
    addi    t1, zero, 0
    div     t2, t0, t1
    addi    t3, zero, -1
    bne     t2, t3, fail
    divu    t2, t0, t1
    bne     t2, t3, fail
    rem     t2, t0, t1
    bne     t2, t0, fail
    remu    t2, t0, t1
    bne     t2, t0, fail

    # The sole signed overflow case is architecturally defined, not host UB.
    lui     t0, 0x80000
    addi    t1, zero, -1
    div     t2, t0, t1
    bne     t2, t0, fail
    rem     t2, t0, t1
    bne     t2, zero, fail

    addi    a0, zero, 42
    sw      a0, 0x404(zero)
    ebreak

fail:
    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    ebreak

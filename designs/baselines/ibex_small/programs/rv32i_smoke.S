    .section .text.init
    .globl _start
    .option norvc
_start:
    lui     sp, 0x8
    addi    t0, zero, 5
    addi    t1, zero, 7
    add     t2, t0, t1
    slli    t3, t2, 2
    sw      t3, 0x400(zero)
    lw      t4, 0x400(zero)
    bne     t3, t4, fail
    sub     t5, t4, t0
    xor     t6, t5, t1
    ori     t6, t6, 0x10
    andi    t6, t6, 0x7f
    slti    a1, t0, 6
    sltiu   a2, t1, 6
    beq     a1, zero, fail
    bne     a2, zero, fail
    jal     ra, make_signature
    addi    t0, zero, 42
    bne     a0, t0, fail
    sw      a0, 0x404(zero)
    fence
    ebreak

make_signature:
    auipc   a0, 0
    addi    a0, zero, 42
    jalr    zero, 0(ra)

fail:
    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    ebreak


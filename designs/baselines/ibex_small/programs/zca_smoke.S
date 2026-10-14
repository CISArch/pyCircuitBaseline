    .section .text.init
    .globl _start
    .option rvc
_start:
    .option push
    .option norvc
    lui     sp, 0x1
    .option pop

    # Quadrant 0: c.addi4spn and compact-register word memory.
    c.addi4spn s0, sp, 16
    c.li      s1, 21
    c.sw      s1, 0(s0)
    c.lw      a0, 0(s0)
    bne       a0, s1, fail

    # Quadrant 2 stack memory.
    c.swsp    s1, 0(sp)
    c.lwsp    t0, 0(sp)
    bne       t0, s1, fail

    # Immediate, shift, and compact-register ALU forms.
    c.li      s0, 10
    c.addi    s0, 1
    addi      t6, zero, 11
    bne       s0, t6, fail

    c.li      a1, 16
    c.srli    a1, 2
    addi      t6, zero, 4
    bne       a1, t6, fail
    c.li      a2, -16
    c.srai    a2, 2
    addi      t6, zero, -4
    bne       a2, t6, fail
    c.andi    a2, 3
    bne       a2, zero, fail

    c.li      s0, 10
    c.li      s1, 3
    c.sub     s0, s1
    addi      t6, zero, 7
    bne       s0, t6, fail
    c.xor     s0, s1
    addi      t6, zero, 4
    bne       s0, t6, fail
    c.or      s0, s1
    addi      t6, zero, 7
    bne       s0, t6, fail
    c.and     s0, s1
    addi      t6, zero, 3
    bne       s0, t6, fail

    c.li      t0, 3
    c.slli    t0, 2
    addi      t6, zero, 12
    bne       t0, t6, fail
    c.mv      t1, t0
    c.add     t1, t0
    addi      t6, zero, 24
    bne       t1, t6, fail

    # LUI and the SP-special immediate form.
    c.lui     t2, 1
    lui       t6, 1
    bne       t2, t6, fail
    c.addi16sp sp, 16
    addi      t6, zero, 0x10
    add       t6, t6, t2
    bne       sp, t6, fail
    c.addi16sp sp, -16

    # Compact conditional and unconditional branches.
    c.li      a0, 0
    c.beqz    a0, beqz_taken
    c.j       fail
beqz_taken:
    c.li      a0, 1
    c.bnez    a0, bnez_taken
    c.j       fail
bnez_taken:
    c.j       jump_taken
    c.j       fail
jump_taken:

    # c.jal + c.jr and c.jalr + c.jr call/return pairs.
    c.jal     cjal_target
cjal_return:
    addi      t6, zero, 31
    bne       t3, t6, fail
    la        t0, cjalr_target
    c.jalr    t0
cjalr_return:
    addi      t6, zero, 47
    bne       t4, t6, fail
    c.j       cross_word_test

cjal_target:
    c.li      t3, 31
    c.jr      ra

cjalr_target:
    addi      t4, zero, 47
    c.jr      ra

    # Force a 32-bit ADDI to start at PC[1]=1, then execute a compressed
    # instruction from the high half of the following word.
    .balign 4
cross_word_test:
    c.nop
    .option push
    .option norvc
    addi      t0, zero, 9
    .option pop
    c.addi    t0, 1
    addi      t6, zero, 10
    bne       t0, t6, fail

    addi      a0, zero, 42
    sw        a0, 0x404(zero)
    c.ebreak

fail:
    addi      a0, zero, -1
    sw        a0, 0x404(zero)
    c.ebreak

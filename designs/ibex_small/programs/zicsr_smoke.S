    .section .text.init
    .globl _start
    .option norvc
_start:
    # Register forms: write, set, clear, and a read with no write intent.
    addi    t0, zero, 0x15
    csrrw   t1, mscratch, t0
    bne     t1, zero, fail
    csrrs   t2, mscratch, zero
    bne     t2, t0, fail

    addi    t3, zero, 2
    csrrs   t4, mscratch, t3
    bne     t4, t0, fail
    addi    t0, zero, 0x17
    csrrc   t4, mscratch, t3
    bne     t4, t0, fail

    # Immediate forms return the old value and update with the five-bit zimm.
    addi    t0, zero, 0x15
    csrrwi  t1, mscratch, 3
    bne     t1, t0, fail
    addi    t0, zero, 3
    csrrsi  t2, mscratch, 4
    bne     t2, t0, fail
    addi    t0, zero, 7
    csrrci  t3, mscratch, 1
    bne     t3, t0, fail
    addi    t0, zero, 6
    csrrs   t4, mscratch, zero
    bne     t4, t0, fail

    # Exercise each writable machine CSR in the checked subset.
    addi    t0, zero, 0x40
    csrrw   zero, mtvec, t0
    csrrs   t1, mtvec, zero
    bne     t1, t0, fail
    csrrw   zero, mstatus, t0
    csrrs   t1, mstatus, zero
    bne     t1, t0, fail
    csrrw   zero, mepc, t0
    csrrs   t1, mepc, zero
    bne     t1, t0, fail
    csrrw   zero, mcause, t0
    csrrs   t1, mcause, zero
    bne     t1, t0, fail

    # Read-only counter views: cycle advances and instret is already nonzero.
    csrrs   a1, cycle, zero
    csrrs   a2, instret, zero
    csrrs   a3, cycle, zero
    bgeu    a1, a3, fail
    beq     a2, zero, fail
    csrrs   a4, cycleh, zero
    csrrs   a5, time, zero
    csrrs   a6, timeh, zero
    csrrs   a7, instreth, zero

    addi    a0, zero, 42
    sw      a0, 0x404(zero)
    ebreak

fail:
    addi    a0, zero, -1
    sw      a0, 0x404(zero)
    ebreak

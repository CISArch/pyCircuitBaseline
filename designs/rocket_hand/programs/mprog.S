# M-extension test program (RV64IM), flat .text @ 0x80000000
    .text
    .globl _start
_start:
    li   x5, 7
    li   x6, -3
    mul   x10, x5, x6      # -21
    mulh  x11, x5, x6      # hi of 7*(-3) = -1
    mulhu x12, x5, x6      # hi of 7*(2^64-3) = 6
    mulhsu x13, x5, x6     # hi of 7*(2^64-3) signed*unsigned = 6
    div   x14, x5, x6      # 7/-3 = -2 (round toward zero)
    rem   x15, x5, x6      # 1
    divu  x16, x5, x6      # 7/(2^64-3) = 0
    remu  x17, x5, x6      # 7
    li   x18, 0x8000000000000000
    li   x19, -1
    div   x20, x18, x19    # overflow -> 0x8000000000000000
    rem   x21, x18, x19    # -> 0
    div   x22, x5, x0      # /0 -> -1
    rem   x23, x5, x0      # -> 7
    divu  x24, x5, x0      # -> -1 (all ones)
    remu  x25, x5, x0      # -> 7
    mulw  x26, x5, x6      # -21 (sext32)
    divw  x27, x5, x6      # -2
    remw  x28, x5, x6      # 1
    divuw x29, x6, x5      # (2^32-3)/7 = 0x24924924 r 1
    remuw x30, x6, x5      # 1
    addi x31, x0, 77       # sentinel: reached the end
done:
    j done                 # self loop @ pc = 4*N

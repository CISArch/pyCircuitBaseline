# A-extension test program (RV64IMA), flat .text @ 0x80000000
    .text
    .globl _start
_start:
    li   x5, 0x80008000
    li   x6, 100
    sw   x6, 0(x5)          # mem = 100
    sc.d x7, x6, 0(x5)      # res=0 -> FAIL: x7=0, mem stays 100
    lr.d x8, 0(x5)          # x8=100, reservation granted
    sc.d x9, x6, 0(x5)      # x9=1, mem=100
    lr.d x10, 0(x5)         # x10=100
    li   x6, 200
    sc.d x11, x6, 0(x5)     # x11=1, mem=200
    amoadd.d x12, x6, 0(x5) # x12=200, mem=400
    amoswap.d x13, x6, 0(x5)# x13=400, mem=200
    amoxor.d x14, x6, 0(x5) # x14=200, mem=0
    amoor.d  x15, x6, 0(x5) # x15=0, mem=200
    li   x6, -5
    amoswap.d x16, x6, 0(x5)# x16=200, mem=-5
    li   x6, 3
    amomin.d x17, x6, 0(x5) # x17=-5, mem=-5
    amomax.d x18, x6, 0(x5) # x18=-5, mem=3
    amominu.d x19, x6, 0(x5)# x19=3, mem=3
    li   x6, 1
    amomaxu.d x20, x6, 0(x5)# x20=3, mem=3
    amomaxu.d x21, x6, 0(x5)# x21=3, mem=3
    lr.d x22, 0(x5)          # x22=3
    sc.d x23, x6, 0(x5)      # x23=1, mem=1
    amoswap.w x24, x6, 0(x5)# x24=1, mem[0..3]=1
    lr.w  x25, 0(x5)         # x25=1
    addi x31, x0, 88
done:
    j done

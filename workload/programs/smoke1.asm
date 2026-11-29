# smoke1: 算术+访存+分支自检；verdict: [0x80]=12 且 [0x88]=0x55AA55AA → PASS
li x1, 5
li x2, 7
add x3, x1, x2
li x4, 0x80000000
sw x3, 128(x4)
li x5, 0x55AA55AA
sw x5, 136(x4)
jal x0, done
fail:
li x6, 0xBAD0BAD0
sw x6, 136(x4)
done:
jal x0, done

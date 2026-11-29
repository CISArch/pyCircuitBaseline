# test_icache：直通形态接口锁定测试（frontend-fe）
# 覆盖：io.req 接收 → s1_paddr 锁存 → TileLink a Get（opcode=4/size=2/mask=0x0F/addr 回传）→
#       tb 充当 L2 注入 d data → io.resp 1 拍脉冲（data=d.data[0:32]）；两次请求背靠背；
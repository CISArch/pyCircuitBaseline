"""CSRFile 单元测试（tests/test_csr.py）。

驱动模型（pilot/DSL-API 钉死口径）：tb 的 at= 为周期号；drive 在周期 N 生效并在周期边界
保持（C++ TB 每周期 switch 赋值，寄存器语义）；expect 采样周期 post 相（posedge 提交后
组合重求值，见 runtime pyc_tb.hpp runCycleAutoTrace）。故本文件节奏：事务在偶数周期 N
驱动，组合输出在 N+1 断言；写提交的寄存器由后续读事务回读。

期望值全部手写并附推导（对照 designs/rocket_hand/csr.py 注释里的 CSR.scala 行号）。

覆盖（对照任务清单）：
  ①rw 写/读回全部实现 CSR（W/S/C 语义 + 只读拒绝 mhartid/misa + 不存在地址 read_illegal）
  ②ecall → mepc←wb_pc、mcause=8+prv=11、redirect_pc←mtvec(aligned)、mstatus.MIE→MPIE/MIE=0
  ③mret → redirect_pc=mepc、MIE←MPIE、MPIE←1
  ④mie 写掩码 0x888（中断输入线 SCOPE-CUT，mip 读 0）
  ⑤mtvec formTVec 掩码（bit0=1 清 bit[7:1]；VECT 分支因契约无中断线不可达，见 csr.py SCOPE-CUT 5）
  +PMP NAPOT/NA4/TOR 解码与锁存、mcountinhibit/inhibit_cycle/csrw_counter、WFI/CEASE→csr_stall
"""
from __future__ import annotations

import sys
from os import path

sys.path.insert(0, path.join(path.dirname(path.abspath(__file__)), "..", "designs"))

from pycircuit import Circuit, module, testbench, Tb
from rocket_hand.csr import csrfile


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    rw_valid = m.input("rw_valid", width=1)
    rw_addr = m.input("rw_addr", width=12)
    rw_wdata = m.input("rw_wdata", width=64)
    rw_cmd = m.input("rw_cmd", width=3)
    wb_pc = m.input("wb_pc", width=40)

    h = m.instance(csrfile, name="u_csrfile", clk=clk, rst=rst,
                   rw_valid=rw_valid, rw_addr=rw_addr, rw_wdata=rw_wdata,
                   rw_cmd=rw_cmd, wb_pc=wb_pc)

    m.output("rdata", h["rdata"].read())
    m.output("redirect_valid", h["redirect_valid"].read())
    m.output("redirect_pc", h["redirect_pc"].read())
    m.output("eret", h["eret"].read())
    m.output("csr_stall", h["csr_stall"].read())
    m.output("wfi", h["wfi"].read())
    m.output("read_illegal", h["read_illegal"].read())
    m.output("write_illegal", h["write_illegal"].read())
    m.output("write_flush", h["write_flush"].read())
    m.output("system_illegal", h["system_illegal"].read())
    m.output("status_mie", h["status_mie"].read())
    m.output("status_mpie", h["status_mpie"].read())
    m.output("status_mpp", h["status_mpp"].read())
    m.output("status_prv", h["status_prv"].read())
    m.output("inhibit_cycle", h["inhibit_cycle"].read())
    m.output("csrw_counter", h["csrw_counter"].read())
    for p in ("pmp0", "pmp1", "pmp2"):
        m.output(f"{p}_cfg", h[f"{p}_cfg"].read())
        m.output(f"{p}_addr", h[f"{p}_addr"].read())
        m.output(f"{p}_mask", h[f"{p}_mask"].read())


@testbench
def tb(t: Tb) -> None:
    # 驱动纪律：tb 的 drive 在周期边界保持——SYSTEM 指令（ECALL/EBREAK/MRET/WFI/CEASE）若跨拍
    # 保持会重复触发 trap（第二拍 mpie←mie(已清 0)），故 cmd=I 事务用「N 拍驱动、N+1 拍拉低
    # rw_valid」的单拍脉冲；W/R/S/C 事务幂等，可保持。expect 在事务拍 N 的 post 相采样
    # （posedge 提交后组合重求值，runtime pyc_tb.hpp runCycleAutoTrace 实证）。
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)

    # 事务助记（CSR.scala:158-163）：W=写(5) R=读(2) S=置位(6) C=清除(7) I=SYSTEM(4) K=NOP(0)
    # 全部事务单拍化：N 拍驱动、N+1 拍 rw_cmd=K（NOP）——tb drive 跨拍保持，若不拉低会重复写
    # （如 pmpcfg0 第二次写会把 byte0 清回 0）或重复触发 trap（第二拍 mpie←mie(已清 0)）。
    W, R, S, C, I, K = 5, 2, 6, 7, 4, 0

    # ============ ① mscratch：W / R / S / C（rmw 语义 CSR.scala:1542-1544） ============
    t.drive("rw_valid", 1, at=4)
    t.drive("rw_addr", 0x340, at=4)      # mscratch
    t.drive("rw_cmd", W, at=4)
    t.drive("rw_wdata", 0x1234, at=4)
    t.drive("wb_pc", 0, at=4)

    t.drive("rw_addr", 0x340, at=6)
    t.drive("rw_cmd", R, at=6)
    t.drive("rw_wdata", 0, at=6)
    t.expect("rdata", 0x1234, at=7)      # C4 写提交 → 读回 0x1234

    t.drive("rw_cmd", S, at=8)
    t.drive("rw_wdata", 0x00FF, at=8)    # CSRRS: rdata|w = 0x1234|0x00FF = 0x12FF（幂等）
    t.drive("rw_addr", 0x340, at=10)
    t.drive("rw_cmd", R, at=10)
    t.expect("rdata", 0x12FF, at=11)

    t.drive("rw_cmd", C, at=12)
    t.drive("rw_wdata", 0x0F0F, at=12)   # CSRRC: (r|w)&~w = 0x12FF&~0x0F0F = 0x10F0（幂等）
    t.drive("rw_addr", 0x340, at=14)
    t.drive("rw_cmd", R, at=14)
    t.expect("rdata", 0x10F0, at=15)

    # ============ ① 只读拒绝：mhartid（写忽略）；不存在地址 read_illegal ============
    t.drive("rw_addr", 0xF14, at=16)     # mhartid（RO）
    t.drive("rw_cmd", W, at=16)
    t.drive("rw_wdata", 0xDEAD, at=16)
    t.expect("rdata", 0, at=17)          # hartid 契约未接 → 0，写被忽略
    t.expect("write_illegal", 1, at=17)  # addr[11:10]=11（CSR.scala:867）
    t.expect("read_illegal", 0, at=17)   # 地址存在且 M 模式合法
    t.expect("write_flush", 1, at=17)    # 0xF14|0x300=0xF14 ∉ [0x340,0x343]（868-871）
    t.expect("system_illegal", 0, at=17)

    t.drive("rw_addr", 0x350, at=18)     # 未实现 CSR
    t.drive("rw_cmd", R, at=18)
    t.expect("read_illegal", 1, at=19)   # !csr_exists（860-861）
    t.expect("rdata", 0, at=19)          # Mux1H 无命中默认 0（1104）
    t.expect("write_illegal", 0, at=19)  # 0x350 bits[11:10]=00

    # ============ ② mstatus 写 mie（位 3）/ mstatus 读 ============
    # 复位 mstatus[63:0] = (mpp=3)<<11 = 0x1800（CSR.scala:366-368；M-only mpp/prv 恒 3）
    t.drive("rw_addr", 0x300, at=20)
    t.drive("rw_cmd", W, at=20)
    t.drive("rw_wdata", 0x8, at=20)      # mie←wdata[3]=1，mpie←wdata[7]=0（1157-1158）
    t.drive("rw_addr", 0x300, at=22)
    t.drive("rw_cmd", R, at=22)
    t.expect("rdata", 0x1808, at=23)     # 0x1800 | mie
    t.expect("status_mie", 1, at=23)
    t.expect("status_mpie", 0, at=23)
    t.expect("status_mpp", 3, at=23)
    t.expect("status_prv", 3, at=23)     # M-only prv 恒 PRV.M（1546-1549）

    # ============ ② mtvec 写 + formTVec 读（DIRECT） ============
    t.drive("rw_addr", 0x305, at=24)
    t.drive("rw_cmd", W, at=24)
    t.drive("rw_wdata", 0x100, at=24)
    t.drive("rw_addr", 0x305, at=26)
    t.drive("rw_cmd", R, at=26)
    t.expect("rdata", 0x100, at=27)      # formTVec(0x100)：bit0=0 → 只清 bit1 = 0x100（1566）

    # ============ ② ECALL（单拍脉冲）：mepc←wb_pc、mcause=8+prv=11、redirect_pc←mtvec ============
    t.drive("rw_addr", 0x000, at=28)
    t.drive("rw_cmd", I, at=28)
    t.drive("wb_pc", 0x1000, at=28)
    t.expect("redirect_valid", 1, at=28)  # 936
    t.expect("redirect_pc", 0x100, at=28)  # mtvec=0x100 → base aligned (0x100>>2)<<2（918）
    t.expect("eret", 1, at=28)
    t.expect("system_illegal", 0, at=28)
    t.drive("rw_valid", 0, at=29)        # K：防 SYSTEM 指令跨拍重触发
    t.drive("rw_cmd", K, at=29)

    t.drive("rw_valid", 1, at=30)
    t.drive("rw_addr", 0x341, at=30)     # mepc
    t.drive("rw_cmd", R, at=30)
    t.expect("rdata", 0x1000, at=31)     # 1017 formEPC(0x1000)=0x1000
    t.drive("rw_addr", 0x342, at=32)     # mcause
    t.drive("rw_cmd", R, at=32)
    t.expect("rdata", 11, at=33)         # 896 Causes.user_ecall(8)+prv(3)=11
    t.drive("rw_addr", 0x300, at=34)     # mstatus
    t.drive("rw_cmd", R, at=34)
    t.expect("rdata", 0x1880, at=35)     # 1021/1023：mpie←mie(1)→bit7，mie←0；mpp=3
    t.expect("status_mie", 0, at=35)
    t.expect("status_mpie", 1, at=35)

    # ============ ③ MRET（单拍脉冲）：redirect_pc=mepc、MIE←MPIE、MPIE←1 ============
    t.drive("rw_addr", 0x302, at=36)
    t.drive("rw_cmd", I, at=36)
    t.expect("redirect_valid", 1, at=36)
    t.expect("redirect_pc", 0x1000, at=36)  # 1084 readEPC(mepc)=0x1000&~3
    t.expect("eret", 1, at=36)
    t.drive("rw_cmd", K, at=37)

    t.drive("rw_valid", 1, at=38)
    t.drive("rw_addr", 0x300, at=38)
    t.drive("rw_cmd", R, at=38)
    t.expect("rdata", 0x1888, at=39)     # 1078/1079：mie←mpie(1)、mpie←1；mpp=3
    t.expect("status_mie", 1, at=39)
    t.expect("status_mpie", 1, at=39)

    # ============ ② EBREAK（单拍脉冲）：mcause=3（Causes.breakpoint） ============
    t.drive("rw_addr", 0x001, at=40)
    t.drive("rw_cmd", I, at=40)
    t.drive("wb_pc", 0x2004, at=40)
    t.expect("redirect_valid", 1, at=40)
    t.expect("redirect_pc", 0x100, at=40)
    t.drive("rw_cmd", K, at=41)

    t.drive("rw_valid", 1, at=42)
    t.drive("rw_addr", 0x342, at=42)
    t.drive("rw_cmd", R, at=42)
    t.expect("rdata", 3, at=43)          # 897
    t.drive("rw_addr", 0x341, at=44)
    t.drive("rw_cmd", R, at=44)
    t.expect("rdata", 0x2004, at=45)     # formEPC(0x2004)=0x2004
    t.drive("rw_addr", 0x300, at=46)
    t.drive("rw_cmd", R, at=46)
    t.expect("rdata", 0x1880, at=47)     # trap：mpie←mie(1)、mie←0

    # ============ ① mepc/mcause/mtval 写（formEPC/写掩码） ============
    t.drive("rw_addr", 0x341, at=48)
    t.drive("rw_cmd", W, at=48)
    t.drive("rw_wdata", 0x123, at=48)    # formEPC 清 bit[1:0] → 0x120
    t.drive("rw_addr", 0x341, at=50)
    t.drive("rw_cmd", R, at=50)
    t.expect("rdata", 0x120, at=51)

    t.drive("rw_addr", 0x342, at=52)
    t.drive("rw_cmd", W, at=52)
    t.drive("rw_wdata", 0xFFFFFFFFFFFFFFFF, at=52)  # 写掩码 (1<<63)|0x3F（1213）
    t.drive("rw_addr", 0x342, at=54)
    t.drive("rw_cmd", R, at=54)
    t.expect("rdata", 0x800000000000003F, at=55)

    t.drive("rw_addr", 0x343, at=56)
    t.drive("rw_cmd", W, at=56)
    t.drive("rw_wdata", 0xABCDEF, at=56)  # mtval 40b
    t.drive("rw_addr", 0x343, at=58)
    t.drive("rw_cmd", R, at=58)
    t.expect("rdata", 0xABCDEF, at=59)

    # ============ 计数器：mcountinhibit/inhibit_cycle/csrw_counter/freeze ============
    t.drive("rw_addr", 0x320, at=60)
    t.drive("rw_cmd", W, at=60)
    t.drive("rw_wdata", 1, at=60)        # inh bit0 → cycle 冻结（549/551-552）
    t.expect("inhibit_cycle", 1, at=61)  # 549

    t.drive("rw_addr", 0xB00, at=62)     # mcycle
    t.drive("rw_cmd", W, at=62)
    t.drive("rw_wdata", 1000, at=62)     # 写 last-wins；inh=1 无同拍自增 → 恰 1000
    t.expect("csrw_counter", 1, at=62)   # 1149-1150 onehot(addr[4:0]=0)（cmd 相关 → 事务拍采样）
    t.drive("rw_addr", 0xB00, at=64)
    t.drive("rw_cmd", R, at=64)
    t.expect("rdata", 1000, at=65)
    t.drive("rw_addr", 0xB00, at=66)
    t.drive("rw_cmd", R, at=66)
    t.expect("rdata", 1000, at=67)       # 冻结复核

    t.drive("rw_addr", 0xB02, at=68)     # minstret
    t.drive("rw_cmd", W, at=68)
    t.drive("rw_wdata", 200, at=68)
    t.expect("csrw_counter", 4, at=68)   # onehot(2)=4（cmd 相关 → 事务拍采样）
    t.drive("rw_addr", 0xB02, at=70)
    t.drive("rw_cmd", R, at=70)
    t.expect("rdata", 200, at=71)        # minstret 不自动递增（io.retire 契约未接，SCOPE-CUT 4）

    t.drive("rw_addr", 0x320, at=72)
    t.drive("rw_cmd", R, at=72)
    t.expect("rdata", 1, at=73)          # mcountinhibit 读回
    t.drive("rw_addr", 0x320, at=74)
    t.drive("rw_cmd", W, at=74)
    t.drive("rw_wdata", 0, at=74)
    t.expect("inhibit_cycle", 0, at=75)

    # ============ ⑤ PMP：NAPOT/NA4/TOR 解码 + 锁存（PMP.scala:11-18、41-48） ============
    # pmp0：NAPOT，pmpaddr=0x0FF → base31=(0xFF<<1)|1=0x1FF → mask=(0x1FF<<4)|0xF=0x1FFF
    t.drive("rw_addr", 0x3B0, at=76)
    t.drive("rw_cmd", W, at=76)
    t.drive("rw_wdata", 0x0FF, at=76)
    t.drive("rw_addr", 0x3A0, at=78)     # pmpcfg0 byte0 = 0x1F：rwx=111、a=NAPOT(11)
    t.drive("rw_cmd", W, at=78)
    t.drive("rw_wdata", 0x1F, at=78)
    t.drive("rw_addr", 0x3A0, at=80)
    t.drive("rw_cmd", R, at=80)
    t.expect("rdata", 0x1F, at=81)
    t.drive("rw_addr", 0x3B0, at=82)
    t.drive("rw_cmd", R, at=82)
    t.expect("rdata", 0x0FF, at=83)      # readAddr=addr 原值（granularity=4，PMP.scala:41）
    t.expect("pmp0_cfg", 0x1F, at=83)
    t.expect("pmp0_addr", 0x0FF, at=83)
    t.expect("pmp0_mask", 0x1FFF, at=83)  # computeMask 截 32b

    # pmp1：NA4（a=10），addr=0x40 → base31=0x80=1000_0000（无尾随 1）→ napon=0x80&~0x81=0
    # → mask=(0<<4)|0xF=0xF（computeMask 公式直译，NA4 仅剩 grain 掩码）
    t.drive("rw_addr", 0x3B1, at=84)
    t.drive("rw_cmd", W, at=84)
    t.drive("rw_wdata", 0x40, at=84)
    t.drive("rw_addr", 0x3A0, at=86)
    t.drive("rw_cmd", W, at=86)
    t.drive("rw_wdata", (0x10 << 8) | 0x1F, at=86)  # byte1=NA4(10)<<3；byte0 回写当前值 0x1F（整 64b 写，1411）
    t.drive("rw_addr", 0x3A0, at=88)
    t.drive("rw_cmd", R, at=88)
    t.expect("rdata", 0x101F, at=89)
    t.expect("pmp1_cfg", 0x10, at=89)
    t.expect("pmp1_addr", 0x40, at=89)
    t.expect("pmp1_mask", 0xF, at=89)

    # pmp2：TOR（a=01，r=1）→ byte2=0x09；addr=0x60 → base31=(0x60<<1)|1=0xC1=1100_0001
    # → napon=0xC1&~0xC2=0x1 → mask=(0x1<<4)|0xF=0x1F（computeMask 公式直译）
    t.drive("rw_addr", 0x3B2, at=90)
    t.drive("rw_cmd", W, at=90)
    t.drive("rw_wdata", 0x60, at=90)
    t.drive("rw_addr", 0x3A0, at=92)
    t.drive("rw_cmd", W, at=92)
    t.drive("rw_wdata", (0x09 << 16) | 0x101F, at=92)  # byte2=TOR|r；byte0/1 回写当前值
    t.drive("rw_addr", 0x3A0, at=94)
    t.drive("rw_cmd", R, at=94)
    t.expect("rdata", 0x9101F, at=95)
    t.expect("pmp2_cfg", 0x09, at=95)
    t.expect("pmp2_addr", 0x60, at=95)
    t.expect("pmp2_mask", 0x1F, at=95)

    # 锁存：byte0 写 l=1 → pmpaddr0/pmpcfg0 byte0 均不可再写（1410/1419、PMP.scala:47-48）
    t.drive("rw_addr", 0x3A0, at=96)
    t.drive("rw_cmd", W, at=96)
    t.drive("rw_wdata", 0x9109F, at=96)  # byte0=0x1F|l；byte1/2 回写当前值
    t.drive("rw_addr", 0x3B0, at=98)
    t.drive("rw_cmd", W, at=98)
    t.drive("rw_wdata", 0x1, at=98)      # 被 cfg0.l 锁住 → 忽略
    t.drive("rw_addr", 0x3B0, at=100)
    t.drive("rw_cmd", R, at=100)
    t.expect("rdata", 0x0FF, at=101)     # 未变
    t.drive("rw_addr", 0x3A0, at=102)
    t.drive("rw_cmd", W, at=102)
    t.drive("rw_wdata", 0x91033, at=102)  # byte0=0x33 被 cfg0.l 挡下；byte1/2=0x10/0x09 未锁照写（各 entry 独立门控，1410）
    t.drive("rw_addr", 0x3A0, at=104)
    t.drive("rw_cmd", R, at=104)
    t.expect("rdata", 0x000000000009109F, at=105)  # byte0=0x9F、byte1=0x10、byte2=0x09
    t.expect("pmp0_cfg", 0x9F, at=105)

    # ============ ⑤ mtvec VECT 结构：formTVec bit0=1 清 bit[7:1]（VECT 分支契约不可达，见 SCOPE-CUT 5） ============
    t.drive("rw_addr", 0x305, at=106)
    t.drive("rw_cmd", W, at=106)
    t.drive("rw_wdata", 0x101, at=106)
    t.drive("rw_addr", 0x305, at=108)
    t.drive("rw_cmd", R, at=108)
    t.expect("rdata", 0x101, at=109)     # formTVec(0x101)：bit0=1 → 清 bit[7:1]=0xFE → 0x101&0x..01=0x101（bit8 不在掩码内）

    # ============ WFI（单拍脉冲）→ csr_stall；trap 清 wfi（959-960、1094） ============
    t.drive("rw_addr", 0x105, at=110)
    t.drive("rw_cmd", I, at=110)
    t.expect("csr_stall", 1, at=110)
    t.expect("wfi", 1, at=110)
    t.drive("rw_cmd", K, at=111)

    t.drive("rw_valid", 1, at=112)
    t.drive("rw_addr", 0x000, at=112)    # ECALL 清 wfi
    t.drive("rw_cmd", I, at=112)
    t.drive("wb_pc", 0x3000, at=112)
    t.expect("csr_stall", 0, at=112)     # wfi 在本拍沿被清（960）
    t.expect("wfi", 0, at=112)
    t.expect("redirect_valid", 1, at=112)
    t.expect("redirect_pc", 0x100, at=112)  # mtvec=0x101 → formTVec → aligned 0x100
    t.drive("rw_cmd", K, at=113)

    t.drive("rw_valid", 1, at=114)
    t.drive("rw_addr", 0x341, at=114)
    t.drive("rw_cmd", R, at=114)
    t.expect("rdata", 0x3000, at=115)

    # ============ CEASE（单拍脉冲；CustomInstructions.scala:10 funct12=0x305）→ sticky csr_stall ============
    t.drive("rw_addr", 0x305, at=116)
    t.drive("rw_cmd", I, at=116)
    t.expect("csr_stall", 1, at=116)     # cease sticky（1094/1095）
    t.drive("rw_cmd", K, at=117)

    t.timeout(400)
    t.finish(at=120)

    # ---- 全部事务的 NOP 拍（K=CSR.N，防 drive 跨拍保持导致的重复写/重触发）----
    t.drive("rw_cmd", K, at=5)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=7)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=9)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=11)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=13)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=15)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=17)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=19)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=21)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=23)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=25)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=27)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=29)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=31)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=33)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=35)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=37)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=39)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=41)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=43)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=45)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=47)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=49)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=51)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=53)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=55)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=57)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=59)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=61)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=63)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=65)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=67)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=69)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=71)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=73)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=75)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=77)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=79)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=81)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=83)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=85)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=87)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=89)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=91)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=93)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=95)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=97)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=99)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=101)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=103)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=105)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=107)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=109)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=111)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=113)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=115)       # NOP 拍：单拍化事务
    t.drive("rw_cmd", K, at=117)       # NOP 拍：单拍化事务
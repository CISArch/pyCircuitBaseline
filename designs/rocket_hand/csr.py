"""CSRFile — rocket-chip v1.6 CSR.scala 的 pyCircuit 手写移植（M-only 子集）。

接口契约（docs/contracts/INSTANCE-CONTRACTS.md csrfile 节，core.py 已实例化）：
    csrfile(m, clk, rst, rw_valid, rw_addr(12), rw_wdata(64), rw_cmd(3), wb_pc(40))
    -> named outputs: rdata(64) / redirect_valid(1) / redirect_pc(40)
    另有多组内部输出（eret/csr_stall/wfi/decode 合法性/status 域/time/pmp* 等，
    契约允许「多出的内部输出随意」），供建模联调与单元测试使用。

行为权威 = docs/contracts/chisel-src/CSR.scala（注释里的行号均指该文件）。
配置投影（本仓库口径，全部有意为之）：
  - usingSupervisor/User/VM/Hypervisor/FPU/Vector/RoCC/Debug/NMI = false（M-only，
    见 docs/ARCHITECTURE.md §范围裁剪）
  - usingCompressed = false（RV64IMA 无 C）→ formEPC/readEPC 清 bit[1:0]（CSR.scala:1564-1565）
  - xLen=64、vaddrBitsExtended=40、mtvecWidth = paddrBits(32) min 64 = 32
    （paddrBits=32 由 CSRFile.ports.txt 反推：io_pmp_N_addr=UInt<30>=paddrBits-2、
     io_pmp_N_mask=UInt<32>=paddrBits）
  - nPMPs=8（ports pmp[8]）、pmpGranularity=4（RocketCore.scala:56 useHypervisor=false 分支）
  - nPerfCounters=0（ports counters[0]）、nBreakpoints=1（ports bp[1]）
  - mtvecInit=Some(0)、mtvecWritable=true（RocketCore.scala:43-44）
  - misa = 只读 RV64IMA+X 常量（任务口径；CSR.scala:1184-1192 写路径按 SCOPE-CUT 关闭）

MStatus 位域说明（CSR.scala:18-59）：bundle asUInt 按「声明序最后一个字段在 LSB」排布，
与 RV64 标准 mstatus 位图逐位吻合（UBE=6、zero1=23:30、SD=63……），故 mstatus CSR 读值
= 寄存器 bit[63:0]，标准软件视图可用。本寄存器只存真实状态位 bit[0:67]（v=64、prv=65:66）；
bit[67:105] 的 dprv/dv/isa/wfi/cease/debug 域是 CSR.scala:938-954 的输出覆盖或独立常量，不存 reg。

SCOPE-CUT 清单（全部显式，对应「不准静默降级」）：
  1. S/U/VS 模式与全部 sstatus/sip/stvec/sepc/medeleg/mideleg/satp 及 sfence.vma 路径：
     任务口径 M-only，CSR.scala 对应 when 块不译（端口层面 INSTANCE-CONTRACTS 亦未含）。
  2. misa 写路径（CSR.scala:1184-1192）关闭：只读常量。
  3. 中断输入线（io.interrupts msip/mtip/meip/debug/seip、rocc_interrupt，CSR.scala:558-585）：
     INSTANCE-CONTRACTS csrfile 签名未含这些输入 → reg_mip 恒 0、read_mip=0、无中断
     pending/取指重定向；mie CSR 可写可读（写掩码 0x888，CSR.scala:1208），mip CSR 只读 0。
  4. io.cause/io.tval/io.exception/io.retire 输入（CSR.scala:895-897/1019/956/550）：契约未含 →
     trap 仅由 ecall/ebreak 发起；mtval 进 trap 写 0；minstret 不自动递增（仅 CSR 写）。
  5. mtvec VECT 分支（CSR.scala:915-917 doVector）结构照写；因 cause MSB 恒 0（无中断线、
     无 io.cause），该分支当前不可达——单测覆盖 formTVec 掩码与 aligned trap 入口。
  6. debug/DCSR（CSR.scala:450-454、971-980）：usingDebug=false 投影，reg_debug=0、singleStep=0。
  7. trigger/breakpoint CSRs（CSR.scala:1374-1405）：SCOPE-CUT（完整端口契约的 bp 输出为
     常量投影 ttype=2/maskmax=4/m=1，Breakpoint.scala:28-29、CSR.scala:1491-1499）。
  8. ungated_clock 门控时钟（CSR.scala:552）：单钟模型，cycle 用 clk。
  9. customCSRs（CSR.scala:748-754、1098-1102、1423-1429）：接口无此端口，tie 0。
"""
from __future__ import annotations

from pycircuit import Circuit, function, module, u
from rocket_hand.params import VADDR, XLEN

# ---------------- 参数/宽度 ----------------
MTVEC_W = 32        # mtvecWidth = paddrBits(32) min xLen（CSR.scala:478）
NPMP = 8            # nPMPs（ports pmp[8]）
MS_W = 67           # mstatus 寄存器存储宽度（至 prv 位；见文件头说明）

# ---------------- CSR 地址（v1.6 Instructions.scala object CSRs；
#    contracts/ 未含该文件，地址按 rocket-chip v1.6 tag 44b0b82 源抄录） ----------------
CSR_MSTATUS = 0x300
CSR_MISA = 0x301
CSR_MIE = 0x304
CSR_MTVEC = 0x305
CSR_MCOUNTINHIBIT = 0x320
CSR_MSCRATCH = 0x340
CSR_MEPC = 0x341
CSR_MCAUSE = 0x342
CSR_MTVAL = 0x343
CSR_MIP = 0x344
CSR_PMPCFG0 = 0x3A0
CSR_PMPCFG2 = 0x3A2     # padTo(maxPMPs=16) 产生的空 cfg 项（CSR.scala:740-742）
CSR_PMPADDR0 = 0x3B0
CSR_MCYCLE = 0xB00
CSR_MINSTRET = 0xB02
CSR_MVENDORID = 0xF11
CSR_MARCHID = 0xF12
CSR_MIMPID = 0xF13
CSR_MHARTID = 0xF14

# ---------------- 常量 ----------------
# misa：RV64IMA+X（CSR.scala:591-606 isaString="IMA"+"X"；（log2(64)-4)<<62 | 位掩码）
MISA_CONST = (2 << 62) | (1 << 0) | (1 << 8) | (1 << 12) | (1 << 23)   # = 0x8000000000801101
SUPPORTED_INT = (1 << 3) | (1 << 7) | (1 << 11)                         # msip/mtip/meip（CSR.scala:380-407）
MCAUSE_WMASK = (1 << 63) | 0x3F        # CSR.scala:1213：MSB + whichInterrupt(6b) 掩码
EPC_MASK = ((1 << VADDR) - 1) ^ 3      # formEPC/readEPC，无 C → 清 bit[1:0]（CSR.scala:1564-1565）
# mstatus 复位：mpp=PRV.M(3)、prv=PRV.M(3)（CSR.scala:366-368）
RESET_MSTATUS = (3 << 11) | (3 << 65)

# mstatus 位域（bundle asUInt 声明序反排=标准位图；CSR.scala:18-59）
MS_IE = 3
MS_MPIE = 7
MS_VS = 9    # 2b
MS_MPP = 11  # 2b
MS_MPRV = 17
MS_SD_RV32 = 31
MS_V = 64
MS_PRV = 65  # 2b
M67 = (1 << MS_W) - 1

@function
def _form_tvec(m, q):
    """1566 formTVec：x & ~(Mux(x(0), 0xFE, 2))。clear = (bit0<<2..7)|2 的移位展开。
    以 @function 内联到各使用点所在 comb shard（独立中间 comb var 会因 change-driven
    唤醒表漏边而 stale——slicebug 微复现已报 lead）。"""
    b = q & u(32, 1)
    clear = ((b << 2) | (b << 3) | (b << 4) | (b << 5) | (b << 6) | (b << 7)) | u(32, 2)
    return q & ~clear

@function
def _sext40_64(m, x):
    """40→64 符号扩展（PYC415 禁 .sext/.zext 方法）。经典 (x<<24)>>a 24 习语：
    zext 到 64 后左移 24 使 MSB 落 bit63，再算术右移补号。
    注：comb 输出里 select/mul 以寄存器派生 wire 为操作数时 change-driven 生成码会漏重算
    （slicebug 微复现，已报 lead），故全模块 comb 路径只用 & | ^ ~ << >> cat 与无 select。"""
    z = x | u(64, 0)
    return z.shl(amount=24).ashr(amount=24)


@module
def csrfile(m: Circuit, clk, rst, rw_valid, rw_addr, rw_wdata, rw_cmd, wb_pc):
    """M-only CSRFile。签名/named outputs 见 INSTANCE-CONTRACTS.md。"""
    ZERO, ONE = u(1, 0), u(1, 1)

    # ---------------- 状态寄存器（CSR.scala:366-552 M-only 子集） ----------------
    ms = m.out("mstatus", clk=clk, rst=rst, width=MS_W, init=u(MS_W, RESET_MSTATUS))   # 366-370
    q_mepc = m.out("mepc", clk=clk, rst=rst, width=VADDR, init=0)                      # 473
    q_mcause = m.out("mcause", clk=clk, rst=rst, width=XLEN, init=0)                   # 474 RegInit(0)
    q_mtval = m.out("mtval", clk=clk, rst=rst, width=VADDR, init=0)                    # 475
    q_mscratch = m.out("mscratch", clk=clk, rst=rst, width=XLEN, init=0)               # 477
    q_mtvec = m.out("mtvec", clk=clk, rst=rst, width=MTVEC_W, init=0)                  # 479-482 mtvecInit=Some(0)
    q_mie = m.out("mie", clk=clk, rst=rst, width=XLEN, init=0)                         # 463
    q_mcountinhibit = m.out("mcountinhibit", clk=clk, rst=rst, width=3, init=0)        # 548 RegInit(0)
    q_cycle = m.out("cycle", clk=clk, rst=rst, width=XLEN, init=0)                     # 551-552
    q_instret = m.out("instret", clk=clk, rst=rst, width=XLEN, init=0)                 # 550
    q_wfi = m.out("wfi", clk=clk, rst=rst, width=1, init=0)                            # 959-960
    q_cease = m.out("cease", clk=clk, rst=rst, width=1, init=0)                        # 1095 RegEnable
    pmp_cfg = [m.out(f"pmp{i}_cfg", clk=clk, rst=rst, width=8, init=0) for i in range(NPMP)]      # 461 PMPReg.cfg
    pmp_addr = [m.out(f"pmp{i}_addr", clk=clk, rst=rst, width=30, init=0) for i in range(NPMP)]   # PMP.scala:36-37 paddrBits-2

    ms_q = ms.out()
    prv = ms_q[MS_PRV:MS_PRV + 2]

    # ---------------- rw 指令/写使能解码（CSR.scala:814、829-832、1149、166-169） ----------------
    # rw_cmd 编码 N=0/R=2/I=4/W=5/S=6/C=7；core 已 maskCmd 门控，这里再与 rw_valid 相与（等价双保险）
    csr_wen = rw_valid & rw_cmd[2:3] & (rw_cmd[0:1] | rw_cmd[1:2])        # 1149 isOneOf(W,S,C)
    system_insn = rw_valid & (rw_cmd == 4)                                # 814 cmd === CSR.I
    insn_call = system_insn & (rw_addr == 0x000)                          # 829-832 ECALL  funct12=0x000
    insn_break = system_insn & (rw_addr == 0x001)                         #          EBREAK funct12=0x001
    insn_ret = system_insn & (rw_addr == 0x302)                           #          MRET   funct12=0x302
    insn_wfi = system_insn & (rw_addr == 0x105)                           #          WFI    funct12=0x105
    insn_cease = system_insn & (rw_addr == 0x305)                         #          CEASE  funct12=0x305（CustomInstructions.scala:10）

    # ---------------- 读 mux（CSR.scala:611-625、669-699、738-745、793、1104 Mux1H） ----------------
    mepc_read = _sext40_64(m, q_mepc.out() & u(VADDR, EPC_MASK))          # 622 readEPC().sextTo
    mtval_read = _sext40_64(m, q_mtval.out())                             # 623
    # 1566 formTVec：x & ~(Mux(x(0), 0xFE, 2))；clear = (bit0<<2..7) | 2 的移位展开
    # （comb 输出里 select/mul 以寄存器派生 wire 为操作数会漏重算，见 _sext40_64 注释）
    # pmpcfg0 打包：byte0=cfg0 在 LSB（CSR.scala:742 Vec asUInt 首元素在低位）
    PCFG_READ = pmp_cfg[7].out() | u(64, 0)
    for _pi in range(7):
        _i = 6 - _pi
        PCFG_READ = (PCFG_READ << 8) | (pmp_cfg[_i].out() | u(64, 0))
    read_mapping = [
        (CSR_MSTATUS, ms_q[0:64]),                                        # 617 read_mstatus = asUInt[63:0]
        (CSR_MISA, u(XLEN, MISA_CONST)),                                  # 616 reg_misa（init=isaMax，只读）
        (CSR_MIE, q_mie.out()),                                           # 620
        (CSR_MTVEC, _form_tvec(m, q_mtvec.out()) | u(XLEN, 0)),           # 608 formTVec.padTo（内联进 rdata shard）
        (CSR_MCOUNTINHIBIT, q_mcountinhibit.out() | u(XLEN, 0)),          # 670
        (CSR_MSCRATCH, q_mscratch.out()),                                 # 621
        (CSR_MEPC, mepc_read),                                            # 622
        (CSR_MCAUSE, q_mcause.out()),                                     # 624
        (CSR_MTVAL, mtval_read),                                          # 623
        (CSR_MIP, u(XLEN, 0)),                                            # 619 read_mip；SCOPE-CUT 3：无中断输入线
        (CSR_PMPCFG0, PCFG_READ),                                         # 742 cfg 字节打包，byte0=LSB
        (CSR_PMPCFG2, u(XLEN, 0)),                                        # 740-742 pad 项读 0
        (CSR_MCYCLE, q_cycle.out()),                                      # 671
        (CSR_MINSTRET, q_instret.out()),                                  # 672
        (CSR_MVENDORID, 0), (CSR_MARCHID, 0), (CSR_MIMPID, 0),            # 793 未覆盖 → 0
        (CSR_MHARTID, u(XLEN, 0)),                                        # 625 io.hartid 契约未接 → 0
    ]
    for i in range(NPMP):
        # pmpGranularity=4 == PMP.lgAlign → readAddr = addr 原值（PMP.scala:41）
        read_mapping.append((CSR_PMPADDR0 + i, pmp_addr[i].out() | u(XLEN, 0)))       # 744
    for i in range(NPMP, 16):
        read_mapping.append((CSR_PMPADDR0 + i, 0))                        # 740 padTo(maxPMPs=16) 读 0

    csr_exists = u(1, 0)                                                  # 859 decodeAny
    for k, _ in read_mapping:
        csr_exists = csr_exists | (rw_addr == k)

    rdata = u(XLEN, 0)                                                    # 1104 Mux1H 默认 0
    for k, v in read_mapping:
        rdata = v if (rw_addr == k) else rdata

    # ---------------- readModifyWriteCSR（CSR.scala:812、1542-1544） ----------------
    c1, c0 = rw_cmd[1:2], rw_cmd[0:1]
    rmw = (rdata | rw_wdata) if c1 else rw_wdata                          # (Mux(cmd(1), rdata, 0) | wdata)
    wdata = (rmw & ~rw_wdata) if (c1 & c0) else rmw                       # & ~Mux(cmd(1,0).andR, wdata, 0)

    # ---------------- cause / tvec / redirect（CSR.scala:895-897、908-919、932、936、1084） ----------------
    cause = ((u(XLEN, 8) + (prv | u(XLEN, 0))) if insn_call               # 896 user_ecall(8)+prv
             else (u(XLEN, 3) if insn_break else u(XLEN, 0)))             # 897 breakpoint(3)；io.cause 契约未接 → 0
    mtvec_base = _form_tvec(m, q_mtvec.out())                             # 1566（内联进本 shard）
    do_vector = mtvec_base[0:1] & cause[63:64] & (cause[0:8].lshr(amount=6) == 0)  # 917（SCOPE-CUT 5：当前恒 0）
    interrupt_offset = (cause[0:6] | u(8, 0)) << 2                       # 915 cause[5:0]<<2（8b）
    interrupt_vec = m.cat(mtvec_base.lshr(amount=8), interrupt_offset)    # 916 Cat(base>>8, offset) = 40b
    aligned_base = mtvec_base.lshr(amount=2).shl(amount=2)                # 918 (b>>2)<<2
    tvec = interrupt_vec if do_vector else (aligned_base | u(VADDR, 0))   # 918
    mepc_q = q_mepc.out()
    redirect_pc = (mepc_q & u(VADDR, EPC_MASK)) if insn_ret else tvec     # 932 → 1084 mret 覆盖（readEPC）
    redirect_valid = insn_call | insn_break | insn_ret                    # 936 eret

    # ---------------- decode 合法性输出（CSR.scala:857-878；契约无 io.decode 端口，由 rw_addr 计算） ----------------
    csr_addr_legal = prv.uge(rw_addr[8:10])                               # 857 prv >= mode(addr)
    read_illegal = (~csr_addr_legal) | (~csr_exists)                      # 860-866（counter/debug/fp 项 M-only 恒 false）
    write_illegal = rw_addr[10:12] == 3                                   # 867 addr(11,10).andR
    addr_m = rw_addr | 0x300                                              # 869 addr | (PRV.M << modeLSB)
    write_flush = ~((addr_m.uge(CSR_MSCRATCH)) & (addr_m.ule(CSR_MTVAL)))  # 868-871
    system_illegal = ~csr_addr_legal                                      # 872-878（wfi/sret 恒允许；MRET addr(10)=0）

    # ---------------- 寄存器写（set() 按行序=last-connect-wins；条件互斥时与 Scala 同拍冲突序一致） ----------------
    csr_stall = q_wfi.out() | q_cease.out()                               # 1094
    inh = q_mcountinhibit.out()

    # mstatus 位域更新内联：(ms_q & ~field_mask) | set_bits（Chisel 域赋值语义）。
    # set_bits = wire 位（先 | u(67,0) 对齐再 <<pos）| 常量位（python int 并入同一 | 链）。

    # cycle（551-552：!csr_stall 每拍 +1，inhibit bit0 门控；ungated_clock SCOPE-CUT 8 单钟）
    q_cycle.set(q_cycle.out() + u(XLEN, 1), when=(~csr_stall) & (~inh[0:1]))
    # instret（550：inc=io.retire 契约未接 → SCOPE-CUT 4 不自动递增，仅 CSR 写）
    # wfi（959-960）
    q_wfi.set(ONE, when=insn_wfi)
    q_wfi.set(ZERO, when=(insn_call | insn_break))                        # 960（pending/interrupts.debug 恒 0）
    # cease（1095 RegEnable(true, insn_cease)，sticky）
    q_cease.set(ONE, when=insn_cease)

    # trap（970-1025 M-only .otherwise 分支；io.exception 契约未接 → SCOPE-CUT 4）
    exception = insn_call | insn_break                                    # 956
    trap_mask = (1 << MS_MPIE) | (0b11 << MS_MPP) | (1 << MS_IE) | (0b11 << MS_PRV)
    trap_set = ((ms_q[MS_IE:MS_IE + 1] | u(MS_W, 0)) << MS_MPIE) | ((3 << MS_MPP) | (3 << MS_PRV))
    ms.set((ms_q & (M67 & ~trap_mask)) | trap_set, when=exception)        # 1021/1022/1023/1024
    q_mepc.set(wb_pc & u(VADDR, EPC_MASK), when=exception)                # 1017 mepc := formEPC(pc)
    q_mcause.set(cause, when=exception)                                   # 1018
    q_mtval.set(u(VADDR, 0), when=exception)                              # 1019 io.tval 契约未接 → 0
    # （1014 v:=false 已含于复位恒 0；1015-1016/1020 mpv/gva/mtval2 为 hypervisor 域，M-only 不译）

    # mret（1048-1091 M-only .otherwise 分支）
    ret_mask = (1 << MS_IE) | (1 << MS_MPIE) | (0b11 << MS_MPP) | (0b11 << MS_PRV)
    ret_set = ((ms_q[MS_MPIE:MS_MPIE + 1] | u(MS_W, 0)) << MS_IE) | ((1 << MS_MPIE) | (3 << MS_MPP) | (3 << MS_PRV))
    ms.set((ms_q & (M67 & ~ret_mask)) | ret_set, when=insn_ret)           # 1078/1079/1080/1082,1087

    # ---------------- CSR 写块（CSR.scala:1149-1236、1408-1422；行序在 trap/mret 后） ----------------
    # mstatus（1155-1183 M-only：仅 mie/mpie 可写；1162 mpp/mprv 写 usingUser 门 → 不写；1182 vs:=formVS=0）
    wr_mask = (1 << MS_IE) | (1 << MS_MPIE) | (0b11 << MS_VS)             # vs 亦被写（=0，1182/1570）
    wr_set = ((wdata[3:4] | u(MS_W, 0)) << MS_IE) | ((wdata[7:8] | u(MS_W, 0)) << MS_MPIE)
    ms.set((ms_q & (M67 & ~wr_mask)) | wr_set, when=csr_wen & (rw_addr == CSR_MSTATUS))  # 1157-1158
    # misa（1184-1192）：SCOPE-CUT 2 只读常量，不写
    # mip（1193-1207）：M-only 无 sip/seip/vssip 写项 → 无操作（SCOPE-CUT 3）
    q_mie.set(wdata & u(XLEN, SUPPORTED_INT), when=csr_wen & (rw_addr == CSR_MIE))                # 1208
    q_mepc.set(wdata[0:VADDR] & u(VADDR, EPC_MASK), when=csr_wen & (rw_addr == CSR_MEPC))         # 1209 formEPC
    q_mscratch.set(wdata, when=csr_wen & (rw_addr == CSR_MSCRATCH))                               # 1210
    q_mtvec.set(wdata[0:MTVEC_W], when=csr_wen & (rw_addr == CSR_MTVEC))                          # 1211-1212 mtvecWritable
    q_mcause.set(wdata & u(XLEN, MCAUSE_WMASK), when=csr_wen & (rw_addr == CSR_MCAUSE))           # 1213
    q_mtval.set(wdata[0:VADDR], when=csr_wen & (rw_addr == CSR_MTVAL))                            # 1214
    q_mcountinhibit.set(wdata[0:3] & u(3, 0b101), when=csr_wen & (rw_addr == CSR_MCOUNTINHIBIT))  # 1233 bit[1] 恒 0
    q_cycle.set(wdata, when=csr_wen & (rw_addr == CSR_MCYCLE))                                    # 1234 writeCounter
    q_instret.set(wdata, when=csr_wen & (rw_addr == CSR_MINSTRET))                                # 1235

    # PMP（1408-1422；pmpGranularity=4 → a 不收敛、readAddr 原值）
    for i in range(NPMP):
        nxt = i + 1 if i + 1 < NPMP else i                                # 1408 tail :+ last（末项 next=自身）
        cfg_i = pmp_cfg[i].out()
        nxt_cfg = pmp_cfg[nxt].out()
        cfg_locked = cfg_i[7:8]                                           # PMP.scala:47 cfgLocked = cfg.l
        nxt_locked = nxt_cfg[7:8]
        nxt_tor = (~nxt_cfg[4:5]) & nxt_cfg[3:4]                          # PMP.scala:45-46 tor = !napot && a(0)
        addr_locked = cfg_locked | (nxt_locked & nxt_tor)                 # PMP.scala:48 addrLocked(next)
        nb = wdata[(8 * i):(8 * i + 8)]                                   # 1411 newCfg = wdata >> ((i*8)%64)
        # 1412-1414：cfg := newCfg；w := newCfg.w && newCfg.r；1516：res := 0（a 不收敛，granularity=4）
        coerced = (nb & u(8, 0x9D)) | (((nb[0:1] & nb[1:2]) | u(8, 0)) << 1)
        pmp_cfg[i].set(coerced, when=csr_wen & (rw_addr == CSR_PMPCFG0) & (~cfg_locked))
        pmp_addr[i].set(wdata[0:30], when=csr_wen & (rw_addr == (CSR_PMPADDR0 + i)) & (~addr_locked))  # 1419-1421

    # csrw_counter（1149-1150）：csr_wen 且 addr ∈ [mcycle, +32) ∪ [mcycleh, +32) → onehot(addr[4:0])
    in_ctr = (rw_addr.uge(CSR_MCYCLE) & rw_addr.ult(CSR_MCYCLE + 32)) | \
             (rw_addr.uge(0xB80) & rw_addr.ult(0xB80 + 32))
    onehot = u(32, 0)
    for i in range(32):
        onehot = (u(32, 1 << i) if (rw_addr[0:5] == i) else onehot)
    csrw_counter = onehot if (csr_wen & in_ctr) else u(32, 0)

    # ---------------- 输出 ----------------
    m.output("rdata", rdata)                                              # 契约（1104）
    m.output("redirect_valid", redirect_valid)                            # 契约（936）
    m.output("redirect_pc", redirect_pc)                                  # 契约（40b）
    m.output("eret", redirect_valid)                                      # 936（同 redirect_valid）
    m.output("csr_stall", csr_stall)                                      # 1094
    m.output("wfi", q_wfi.out())                                          # 1096 io.status.wfi
    m.output("read_illegal", read_illegal)                                # 860-866
    m.output("write_illegal", write_illegal)                              # 867
    m.output("write_flush", write_flush)                                  # 868-871
    m.output("system_illegal", system_illegal)                            # 872-878
    m.output("status_mie", ms_q[MS_IE:MS_IE + 1])                         # 938
    m.output("status_mpie", ms_q[MS_MPIE:MS_MPIE + 1])                    # 938
    m.output("status_mpp", ms_q[MS_MPP:MS_MPP + 2])                       # 938
    m.output("status_prv", prv)                                           # 938（恒 PRV.M）
    m.output("time", q_cycle.out())                                       # 1093 io.time := reg_cycle
    m.output("inhibit_cycle", inh[0:1])                                   # 549
    m.output("csrw_counter", csrw_counter)                                # 1149-1150
    for i in range(NPMP):
        cfg_i = pmp_cfg[i].out()
        a0 = cfg_i[3:4]
        base31 = m.cat(pmp_addr[i].out(), a0)                             # PMP.scala:57 Cat(addr, a(0))；(G-1)>>lgAlign=0
        napon = base31 & ~(base31 + u(31, 1))                             # base & ~(base+1)
        # PMP.scala:13-14、58：Cat(mask, 0xF) 赋给 UInt<32> 截位 → (napon[27:0]<<4)|0xF
        mask32 = ((napon[0:28] | u(32, 0)) << 4) | u(32, 0xF)
        m.output(f"pmp{i}_cfg", cfg_i)                                    # 589 io.pmp := reg_pmp.map(PMP(_))
        m.output(f"pmp{i}_addr", pmp_addr[i].out())                       # PMP.scala:14 addr 直通
        m.output(f"pmp{i}_mask", mask32)                                  # PMP.scala:15 computeMask（截 32b）
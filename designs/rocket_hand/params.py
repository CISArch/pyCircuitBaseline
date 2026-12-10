"""全仓库共享参数（权威来源：docs/contracts/firrtl-ports/*.ports.txt + CSR.scala/Consts.scala）。
改动须在任务板声明（AGENTS.md 写权限表）。"""

# 数据宽度（Rocket v1.6 DefaultConfig, FIRRTL 实测）
XLEN = 64            # 整数寄存器/数据通路
VADDR = 40           # 虚拟地址/PC 位宽（imem.req.bits.pc = UInt<40>）
PADDR = 40           # 物理地址（dmem.req.bits.addr = UInt<40>）
GMEM_ASID = 1        # FIRRTL: asid = UInt<1>（单 ASID 配置）
DMEM_TAG = 7         # dmem req/resp tag 位宽
IMEM_MASK = 2        # 取指 mask（RVC 16b 粒度）
BTB_ENTRY = 5        # imem.resp.bits.btb.entry = UInt<5>
BHT_HISTORY = 8      # bht.history = UInt<8>

# CSR 域
PRV_WIDTH = 2        # mstatus.prv = UInt<2>
MXL = 2              # RV64 (ISA=...64 的 mxl 编码=2)

# 访存
MEM_BASE = 0x80000000        # DRAM 基址（PMA cacheable 区域下界）
MEM_SIZE = 1 << 25           # 32 MiB（对齐 essent r18 基准口径）
IMEM_SIZE = 1 << 20          # 1 MiB 取指阵列（phase-1 I/D 独立）
RESP_LATENCY = 2             # 阻塞式访存：s2 响应（fire+2 拍）
DCACHE_SETS = 64             # 简化缓存参数（结构保留、内部简化）
DCACHE_WAYS = 2
DCACHE_LINE_BYTES = 64

# 分支预测（简化）
BTB_SETS = 128
BTB_TAG = 7

# MulDiv（Multiplier.scala mulDivParams 默认）
DIV_UNROLL = 1
MUL_UNROLL = 1               # pipelinedMul=False 时 MulDiv 内做 mul；True 时 PipelinedMultiplier(2)
PIPELINED_MUL = True         # v1.6 Rocket 默认 pipelinedMul=true（RocketCore.scala 构造参数）

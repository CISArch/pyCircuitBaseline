# BreakpointUnit —— rocket-chip v1.6 Breakpoint.scala 逐行移植（pyCircuit DSL）
# 端口权威：docs/contracts/firrtl-ports/BreakpointUnit.ports.txt（nBreakpoints=1，fir io.bp = Vec[1]）。
# 行为权威：docs/contracts/chisel-src/Breakpoint.scala（注释内标注 Scala 行号）。
# 端口命名：PORTING-RULES #2 bundle 展平（io.status.debug → io_status_debug；io.bp[0].control.tmatch →
#   io_bp_0_control_tmatch；io.bpwatch[0].valid[0] → io_bpwatch_0_valid_0）。named-output 习语返回。
# 契约偏离声明：
# 1. 零宽端口剔除：io_bp_0_textra_mvalue/svalue、io_mcontext、io_scontext 在 ports.txt 中为 UInt<0>
#    （本配置 mcontextWidth=scontextWidth=0），LowerTypes 后即不存在；pyc 不支持 0 宽端口，且
#    Breakpoint.scala:66-69 的 contextMatch 两分支在 0 宽下恒 true——端口省略 + 逻辑恒真等价。
# 2. SCOPE-CUT：无（n=1 的 fold 语义完整；textra/mselect 等端口按契约保留、按源码在 0 宽配置下不参与匹配）。
from pycircuit import Circuit, module, u, zext
from pycircuit.hw import cat

VADDR = 39      # ports.txt：pc/ea/address = UInt<39>（vaddrBits）
MASK_MAX = 4    # Breakpoint.scala:35 def maskMax = 4（NAPOT 掩码深度）

# io_status 字段名与位宽（ports.txt 顺序）
_STATUS_FIELDS = [
    ("debug", 1), ("cease", 1), ("wfi", 1), ("isa", 32), ("dprv", 2), ("dv", 1), ("prv", 2),
    ("v", 1), ("sd", 1), ("zero2", 23), ("mpv", 1), ("gva", 1), ("mbe", 1), ("sbe", 1),
    ("sxl", 2), ("uxl", 2), ("sd_rv32", 1), ("zero1", 8), ("tsr", 1), ("tw", 1), ("tvm", 1),
    ("mxr", 1), ("sum", 1), ("mprv", 1), ("xs", 2), ("fs", 2), ("mpp", 2), ("vs", 2),
    ("spp", 1), ("mpie", 1), ("ube", 1), ("spie", 1), ("upie", 1), ("mie", 1), ("hie", 1),
    ("sie", 1), ("uie", 1),
]

# Breakpoint.scala:27-31 BPControl（useBPWatch=false：action 1 位、reserved = xLen-24 = 40）
_CTRL_FIELDS = [
    ("ttype", 4), ("dmode", 1), ("maskmax", 6), ("reserved", 40), ("action", 1), ("chain", 1),
    ("zero", 2), ("tmatch", 2), ("m", 1), ("h", 1), ("s", 1), ("u", 1), ("x", 1), ("w", 1),
    ("r", 1),
]


def bp_ref(cfg, pc, ea):
    """Python 参考模型（Breakpoint.scala 行为；cfg 为 tdata/状态字典）。"""
    prv_sel = (cfg["u"], cfg["s"], cfg["h"], cfg["m"])[cfg["prv"] & 3]
    en = (cfg["debug"] == 0) and prv_sel                      # Breakpoint.scala:32 enabled
    mask0 = cfg["tmatch"] & 1
    mask1 = mask0 & (cfg["address"] & 1)
    mask2 = mask1 & ((cfg["address"] >> 1) & 1)
    mask = (mask2 << 2) | (mask1 << 1) | mask0                # Breakpoint.scala:74-75
    M39 = (1 << 39) - 1

    def am(xv):
        pow2 = (((~xv | mask) & M39) == ((~cfg["address"] | mask) & M39))   # Breakpoint.scala:78
        rng = (1 if xv >= cfg["address"] else 0) ^ mask0                    # Breakpoint.scala:80-81
        return rng if (cfg["tmatch"] >> 1) & 1 else pow2                    # Breakpoint.scala:82

    r = en and cfg["r"] and am(ea)                            # Breakpoint.scala:88
    w = en and cfg["w"] and am(ea)                            # Breakpoint.scala:89
    x = en and cfg["x"] and am(pc)                            # Breakpoint.scala:90
    end = cfg["chain"] == 0                                   # Breakpoint.scala:91（n=1：fold 初值全 1）
    act0 = cfg["action"] == 0                                 # action=0 → 特权异常；1 → debug
    fire_r, fire_w, fire_x = end and r, end and w, end and x
    return {
        "xcpt_if": int(fire_x and act0), "xcpt_ld": int(fire_r and act0), "xcpt_st": int(fire_w and act0),
        "debug_if": int(fire_x and not act0), "debug_ld": int(fire_r and not act0), "debug_st": int(fire_w and not act0),
        "bpwatch_0_valid_0": int(fire_r or fire_w or fire_x), "bpwatch_0_rvalid_0": int(fire_r),
        "bpwatch_0_wvalid_0": int(fire_w), "bpwatch_0_ivalid_0": int(fire_x),
    }


@module(name="BreakpointUnit")
def breakpoint_unit(m: Circuit, clk, rst,
                    io_status_debug, io_status_cease, io_status_wfi, io_status_isa,
                    io_status_dprv, io_status_dv, io_status_prv, io_status_v, io_status_sd,
                    io_status_zero2, io_status_mpv, io_status_gva, io_status_mbe, io_status_sbe,
                    io_status_sxl, io_status_uxl, io_status_sd_rv32, io_status_zero1,
                    io_status_tsr, io_status_tw, io_status_tvm, io_status_mxr, io_status_sum,
                    io_status_mprv, io_status_xs, io_status_fs, io_status_mpp, io_status_vs,
                    io_status_spp, io_status_mpie, io_status_ube, io_status_spie, io_status_upie,
                    io_status_mie, io_status_hie, io_status_sie, io_status_uie,
                    io_bp_0_control_ttype, io_bp_0_control_dmode, io_bp_0_control_maskmax,
                    io_bp_0_control_reserved, io_bp_0_control_action, io_bp_0_control_chain,
                    io_bp_0_control_zero, io_bp_0_control_tmatch, io_bp_0_control_m,
                    io_bp_0_control_h, io_bp_0_control_s, io_bp_0_control_u, io_bp_0_control_x,
                    io_bp_0_control_w, io_bp_0_control_r, io_bp_0_address,
                    io_bp_0_textra_mselect, io_bp_0_textra_pad2, io_bp_0_textra_pad1,
                    io_bp_0_textra_sselect, io_pc, io_ea):
    # enabled（Breakpoint.scala:32）：!status.debug && Cat(m,h,s,u)(prv)
    sel = io_bp_0_control_u
    sel = io_bp_0_control_s if (io_status_prv == u(2, 1)) else sel
    sel = io_bp_0_control_h if (io_status_prv == u(2, 2)) else sel
    sel = io_bp_0_control_m if (io_status_prv == u(2, 3)) else sel
    en = (~io_status_debug) & sel
    # contextMatch 恒真（Breakpoint.scala:66-69：mcontextWidth=scontextWidth=0 → 两分支均 false）
    cx = u(1, 1)
    # NAPOT 掩码（Breakpoint.scala:74-75 scanLeft；maskMax=4 → 3 位）
    mask0 = io_bp_0_control_tmatch[0:1]
    mask1 = mask0 & io_bp_0_address[0:1]
    mask2 = mask1 & io_bp_0_address[1:2]
    mask3 = cat(mask2, mask1, mask0)
    # 地址匹配（Breakpoint.scala:77-82）：tmatch(1)=1 → 范围（≥ 异或 tmatch(0)）；否则 NAPOT/精确
    tmatch1 = io_bp_0_control_tmatch[1:2]
    am_ea = (((io_ea >= io_bp_0_address) ^ mask0)
             if tmatch1 else
             (((~io_ea | mask3) == (~io_bp_0_address | mask3))))
    am_pc = (((io_pc >= io_bp_0_address) ^ mask0)
             if tmatch1 else
             (((~io_pc | mask3) == (~io_bp_0_address | mask3))))
    r_hit = en & io_bp_0_control_r & am_ea & cx            # Breakpoint.scala:88
    w_hit = en & io_bp_0_control_w & am_ea & cx            # Breakpoint.scala:89
    x_hit = en & io_bp_0_control_x & am_pc & cx            # Breakpoint.scala:90
    end = ~io_bp_0_control_chain                           # Breakpoint.scala:91
    act0 = io_bp_0_control_action == u(1, 0)               # Breakpoint.scala:120（fir 同款编码）
    fire_r = end & r_hit                                   # n=1：fold 累计器初值 (1,1,1)
    fire_w = end & w_hit
    fire_x = end & x_hit
    m.output("xcpt_if", fire_x & act0)                     # Breakpoint.scala:114-115
    m.output("xcpt_ld", fire_r & act0)                     # Breakpoint.scala:100-101
    m.output("xcpt_st", fire_w & act0)                     # Breakpoint.scala:107-108
    m.output("debug_if", fire_x & ~act0)
    m.output("debug_ld", fire_r & ~act0)
    m.output("debug_st", fire_w & ~act0)
    m.output("bpwatch_0_action", zext(io_bp_0_control_action, width=3))     # Breakpoint.scala:97
    m.output("bpwatch_0_valid_0", fire_r | fire_w | fire_x)                 # Breakpoint.scala:98-99/105-106
    m.output("bpwatch_0_rvalid_0", fire_r)                                  # Breakpoint.scala:101
    m.output("bpwatch_0_wvalid_0", fire_w)                                  # Breakpoint.scala:108
    m.output("bpwatch_0_ivalid_0", fire_x)                                  # Breakpoint.scala:115

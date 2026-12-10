# BreakpointUnit 单元测试（tests/test_breakpoint.py）
# 期望值由测试内 Python 参考模型 bp_ref 计算（逐条对应 Breakpoint.scala 行为，见 designs/rocket_hand/breakpoint.py）。
# 组合逻辑：配置于拍 s 驱动、s+2 采样（pilot 实测口径）。
# 验证口径：pycircuit.cli build --target cpp → cpp_executable 退出码 0。
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_dsg = os.path.abspath(os.path.join(_here, "..", "designs"))
if _dsg not in sys.path:
    sys.path.insert(0, _dsg)

from pycircuit import Circuit, module, testbench, Tb, u
from rocket_hand.breakpoint import breakpoint_unit, bp_ref, _STATUS_FIELDS, _CTRL_FIELDS

M39 = (1 << 39) - 1

OUT_PORTS = ["xcpt_if", "xcpt_ld", "xcpt_st", "debug_if", "debug_ld", "debug_st",
             "bpwatch_0_valid_0", "bpwatch_0_rvalid_0", "bpwatch_0_wvalid_0", "bpwatch_0_ivalid_0"]

# 参考模型自检（NAPOT/范围/门控语义）
_BASE = dict(debug=0, prv=3, tmatch=0, action=0, chain=0, m=1, h=0, s=0, u=0, r=0, w=0, x=0, address=0x1000)
_a = dict(_BASE, x=1)
assert bp_ref(_a, 0x1000, 0) == dict(xcpt_if=1, xcpt_ld=0, xcpt_st=0, debug_if=0, debug_ld=0, debug_st=0,
                                     bpwatch_0_valid_0=1, bpwatch_0_rvalid_0=0, bpwatch_0_wvalid_0=0, bpwatch_0_ivalid_0=1)
_n = dict(_BASE, tmatch=1, address=0x1001, w=1)
assert bp_ref(_n, 0, 0x1002)["xcpt_st"] == 1 and bp_ref(_n, 0, 0x1004)["xcpt_st"] == 0
_g = dict(_BASE, tmatch=2, address=0x2000, r=1)
assert bp_ref(_g, 0, 0x2000)["xcpt_ld"] == 1 and bp_ref(_g, 0, 0x1FFF)["xcpt_ld"] == 0


def _case(**kw):
    c = dict(_BASE)
    c.update(kw)
    return c


# (标注, cfg, pc, ea)
CASES = [
    ("EXACT x 命中 action=0 → xcpt_if（Breakpoint.scala:114-115）",
     _case(x=1, address=0x1000), 0x1000, 0),
    ("EXACT x 命中 action=1 → debug_if（Breakpoint.scala:115-116）",
     _case(x=1, address=0x1000, action=1), 0x1000, 0),
    ("EXACT 未命中 pc=+4 → 全 0（Breakpoint.scala:78 精确等值）",
     _case(x=1, address=0x1000), 0x1004, 0),
    ("NAPOT 4B addr 尾 1（掩码 bit0）ea 内命中 → xcpt_st（Breakpoint.scala:74-78）",
     _case(tmatch=1, address=0x1001, w=1), 0, 0x1002),
    ("NAPOT 4B 界外 ea=0x1004 → 0（掩码只忽略 bit0）",
     _case(tmatch=1, address=0x1001, w=1), 0, 0x1004),
    ("NAPOT 8B addr 尾 11（掩码 bit0-1）ea=0x1007 命中 → xcpt_ld",
     _case(tmatch=1, address=0x1003, r=1), 0, 0x1007),
    ("NAPOT 8B 界外 ea=0x1008 → 0",
     _case(tmatch=1, address=0x1003, r=1), 0, 0x1008),
    ("GE tmatch=2：ea==addr 命中 → xcpt_ld（Breakpoint.scala:80-81 ≥ 未取反）",
     _case(tmatch=2, address=0x2000, r=1), 0, 0x2000),
    ("GE 界外 ea<addr → 0",
     _case(tmatch=2, address=0x2000, r=1), 0, 0x1FFF),
    ("LT tmatch=3：ea<addr 命中 → xcpt_ld（tmatch(0)=1 求反）",
     _case(tmatch=3, address=0x2000, r=1), 0, 0x1FFF),
    ("LT 边界 ea==addr → 0（≥ 求反后为假）",
     _case(tmatch=3, address=0x2000, r=1), 0, 0x2000),
    ("prv 门控 m=1/prv=U(0) → 禁用（Breakpoint.scala:32 Cat(m,h,s,u)(prv)）",
     _case(x=1, prv=0), 0x1000, 0),
    ("prv 门控 m=1/prv=M(3) → 命中",
     _case(x=1, prv=3), 0x1000, 0),
    ("status.debug=1 → 禁用（enabled = !debug && …）",
     _case(x=1, debug=1), 0x1000, 0),
    ("chain=1 → 全 0（n=1 链首无前驱可闭合，Breakpoint.scala:91 end=false）",
     _case(x=1, w=1, chain=1), 0x1000, 0x1000),
    ("r+w 同拍命中 → xcpt_ld/st 与 bpwatch valid/rvalid/wvalid 并发（Breakpoint.scala:100-108）",
     _case(r=1, w=1, address=0x3000), 0, 0x3000),
    ("x 只看 pc 不看 ea：pc 命中、ea 不命中 → 仅 if 系输出（Breakpoint.scala:88 vs 90）",
     _case(x=1, w=1, address=0x4000), 0x4000, 0x10),
]


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    io_status_debug = m.input("io_status_debug", width=1)
    io_status_cease = m.input("io_status_cease", width=1)
    io_status_wfi = m.input("io_status_wfi", width=1)
    io_status_isa = m.input("io_status_isa", width=32)
    io_status_dprv = m.input("io_status_dprv", width=2)
    io_status_dv = m.input("io_status_dv", width=1)
    io_status_prv = m.input("io_status_prv", width=2)
    io_status_v = m.input("io_status_v", width=1)
    io_status_sd = m.input("io_status_sd", width=1)
    io_status_zero2 = m.input("io_status_zero2", width=23)
    io_status_mpv = m.input("io_status_mpv", width=1)
    io_status_gva = m.input("io_status_gva", width=1)
    io_status_mbe = m.input("io_status_mbe", width=1)
    io_status_sbe = m.input("io_status_sbe", width=1)
    io_status_sxl = m.input("io_status_sxl", width=2)
    io_status_uxl = m.input("io_status_uxl", width=2)
    io_status_sd_rv32 = m.input("io_status_sd_rv32", width=1)
    io_status_zero1 = m.input("io_status_zero1", width=8)
    io_status_tsr = m.input("io_status_tsr", width=1)
    io_status_tw = m.input("io_status_tw", width=1)
    io_status_tvm = m.input("io_status_tvm", width=1)
    io_status_mxr = m.input("io_status_mxr", width=1)
    io_status_sum = m.input("io_status_sum", width=1)
    io_status_mprv = m.input("io_status_mprv", width=1)
    io_status_xs = m.input("io_status_xs", width=2)
    io_status_fs = m.input("io_status_fs", width=2)
    io_status_mpp = m.input("io_status_mpp", width=2)
    io_status_vs = m.input("io_status_vs", width=2)
    io_status_spp = m.input("io_status_spp", width=1)
    io_status_mpie = m.input("io_status_mpie", width=1)
    io_status_ube = m.input("io_status_ube", width=1)
    io_status_spie = m.input("io_status_spie", width=1)
    io_status_upie = m.input("io_status_upie", width=1)
    io_status_mie = m.input("io_status_mie", width=1)
    io_status_hie = m.input("io_status_hie", width=1)
    io_status_sie = m.input("io_status_sie", width=1)
    io_status_uie = m.input("io_status_uie", width=1)
    io_bp_0_control_ttype = m.input("io_bp_0_control_ttype", width=4)
    io_bp_0_control_dmode = m.input("io_bp_0_control_dmode", width=1)
    io_bp_0_control_maskmax = m.input("io_bp_0_control_maskmax", width=6)
    io_bp_0_control_reserved = m.input("io_bp_0_control_reserved", width=40)
    io_bp_0_control_action = m.input("io_bp_0_control_action", width=1)
    io_bp_0_control_chain = m.input("io_bp_0_control_chain", width=1)
    io_bp_0_control_zero = m.input("io_bp_0_control_zero", width=2)
    io_bp_0_control_tmatch = m.input("io_bp_0_control_tmatch", width=2)
    io_bp_0_control_m = m.input("io_bp_0_control_m", width=1)
    io_bp_0_control_h = m.input("io_bp_0_control_h", width=1)
    io_bp_0_control_s = m.input("io_bp_0_control_s", width=1)
    io_bp_0_control_u = m.input("io_bp_0_control_u", width=1)
    io_bp_0_control_x = m.input("io_bp_0_control_x", width=1)
    io_bp_0_control_w = m.input("io_bp_0_control_w", width=1)
    io_bp_0_control_r = m.input("io_bp_0_control_r", width=1)
    io_bp_0_address = m.input("io_bp_0_address", width=39)
    io_bp_0_textra_mselect = m.input("io_bp_0_textra_mselect", width=1)
    io_bp_0_textra_pad2 = m.input("io_bp_0_textra_pad2", width=48)
    io_bp_0_textra_pad1 = m.input("io_bp_0_textra_pad1", width=1)
    io_bp_0_textra_sselect = m.input("io_bp_0_textra_sselect", width=1)
    io_pc = m.input("io_pc", width=39)
    io_ea = m.input("io_ea", width=39)
    h = m.instance(breakpoint_unit, name="bpu", clk=clk, rst=rst,
                   io_status_debug=io_status_debug,
                   io_status_cease=io_status_cease,
                   io_status_wfi=io_status_wfi,
                   io_status_isa=io_status_isa,
                   io_status_dprv=io_status_dprv,
                   io_status_dv=io_status_dv,
                   io_status_prv=io_status_prv,
                   io_status_v=io_status_v,
                   io_status_sd=io_status_sd,
                   io_status_zero2=io_status_zero2,
                   io_status_mpv=io_status_mpv,
                   io_status_gva=io_status_gva,
                   io_status_mbe=io_status_mbe,
                   io_status_sbe=io_status_sbe,
                   io_status_sxl=io_status_sxl,
                   io_status_uxl=io_status_uxl,
                   io_status_sd_rv32=io_status_sd_rv32,
                   io_status_zero1=io_status_zero1,
                   io_status_tsr=io_status_tsr,
                   io_status_tw=io_status_tw,
                   io_status_tvm=io_status_tvm,
                   io_status_mxr=io_status_mxr,
                   io_status_sum=io_status_sum,
                   io_status_mprv=io_status_mprv,
                   io_status_xs=io_status_xs,
                   io_status_fs=io_status_fs,
                   io_status_mpp=io_status_mpp,
                   io_status_vs=io_status_vs,
                   io_status_spp=io_status_spp,
                   io_status_mpie=io_status_mpie,
                   io_status_ube=io_status_ube,
                   io_status_spie=io_status_spie,
                   io_status_upie=io_status_upie,
                   io_status_mie=io_status_mie,
                   io_status_hie=io_status_hie,
                   io_status_sie=io_status_sie,
                   io_status_uie=io_status_uie,
                   io_bp_0_control_ttype=io_bp_0_control_ttype,
                   io_bp_0_control_dmode=io_bp_0_control_dmode,
                   io_bp_0_control_maskmax=io_bp_0_control_maskmax,
                   io_bp_0_control_reserved=io_bp_0_control_reserved,
                   io_bp_0_control_action=io_bp_0_control_action,
                   io_bp_0_control_chain=io_bp_0_control_chain,
                   io_bp_0_control_zero=io_bp_0_control_zero,
                   io_bp_0_control_tmatch=io_bp_0_control_tmatch,
                   io_bp_0_control_m=io_bp_0_control_m,
                   io_bp_0_control_h=io_bp_0_control_h,
                   io_bp_0_control_s=io_bp_0_control_s,
                   io_bp_0_control_u=io_bp_0_control_u,
                   io_bp_0_control_x=io_bp_0_control_x,
                   io_bp_0_control_w=io_bp_0_control_w,
                   io_bp_0_control_r=io_bp_0_control_r,
                   io_bp_0_address=io_bp_0_address,
                   io_bp_0_textra_mselect=io_bp_0_textra_mselect,
                   io_bp_0_textra_pad2=io_bp_0_textra_pad2,
                   io_bp_0_textra_pad1=io_bp_0_textra_pad1,
                   io_bp_0_textra_sselect=io_bp_0_textra_sselect,
                   io_pc=io_pc,
                   io_ea=io_ea,                   )
    for name in OUT_PORTS:
        m.output(name, h[name].read())


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    drive_names = ["io_status_debug", "io_status_prv", "io_bp_0_control_tmatch",
                   "io_bp_0_control_action", "io_bp_0_control_chain", "io_bp_0_control_m",
                   "io_bp_0_control_h", "io_bp_0_control_s", "io_bp_0_control_u",
                   "io_bp_0_control_r", "io_bp_0_control_w", "io_bp_0_control_x",
                   "io_bp_0_address", "io_pc", "io_ea"]
    for i, (_tag, cfg, pc, ea) in enumerate(CASES):
        s = 8 + i * 4
        vals = {
            "io_status_debug": cfg["debug"], "io_status_prv": cfg["prv"],
            "io_bp_0_control_tmatch": cfg["tmatch"], "io_bp_0_control_action": cfg["action"],
            "io_bp_0_control_chain": cfg["chain"], "io_bp_0_control_m": cfg["m"],
            "io_bp_0_control_h": cfg["h"], "io_bp_0_control_s": cfg["s"], "io_bp_0_control_u": cfg["u"],
            "io_bp_0_control_r": cfg["r"], "io_bp_0_control_w": cfg["w"], "io_bp_0_control_x": cfg["x"],
            "io_bp_0_address": cfg["address"] & M39, "io_pc": pc & M39, "io_ea": ea & M39,
        }
        for n in drive_names:
            t.drive(n, vals[n], at=s)
        exp = bp_ref(cfg, pc, ea)
        for n in OUT_PORTS:
            t.expect(n, exp[n], at=s + 2)
    t.timeout(400)
    t.finish(at=8 + len(CASES) * 4 + 8)
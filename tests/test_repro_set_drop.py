# 最小复现：父模块寄存器 set(子实例输出.read()) 被 pycc 发射器静默丢弃（dev@15b4c7d）
# 期望：R 应跟随 A 计数（+1 延迟）；实测 R 恒 0 —— 无任何 R 赋值代码生成。
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def counter(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    cnt = m.out("cnt", clk=clk, rst=rst, width=8, init=u(8, 0))
    cnt.set(cnt.out() + u(8, 1))
    m.output("cnt_o", cnt)


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    h = m.instance(counter, name="u_cnt", clk=clk, rst=rst)
    cap = h.read()
    r = m.out("r", clk=clk, rst=rst, width=8, init=u(8, 0))
    r.set(cap)          # ← 这条 set 的 D 生成码缺失（bug 复现点）
    r2 = m.out("r2", clk=clk, rst=rst, width=8, init=u(8, 0))
    r2.set(cap & u(8, 255))   # 平凡与运算形式（同样缺失 → 非表达式形态问题）
    m.output("r_o", r)
    m.output("r2_o", r2)


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.timeout(200)
    # 3 拍后 R 应 = 1（cnt=1 的延迟采样）
    t.expect("r_o", 1, at=12)
    t.finish(at=30)

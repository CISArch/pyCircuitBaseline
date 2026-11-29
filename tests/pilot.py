# 试点：验证 本仓库 测试范式端到端可用（已钉死的 API 事实见 docs/contracts/DSL-API.md）
from __future__ import annotations

from pycircuit import Circuit, module, testbench, Tb, u


@module
def addsub(m: Circuit, a, b, sub):
    """child: 多输出=等宽 vec（窄位零扩展对齐）；父侧按 lane 提取。clk/rst 由子模块自取。"""
    clk = m.clock("clk")
    rst = m.reset("rst")
    sm = a + b
    diff = a - b
    out = diff if sub != u(1, 0) else sm   # wire 直接参与 python-if = mux
    eq = a == b
    eq8 = u(8, 255) if eq else u(8, 0)       # lane 等宽化（mux 字面量分支）
    return m.vec(out, eq8)


@module
def build(m: Circuit) -> None:
    clk = m.clock("clk")
    rst = m.reset("rst")
    a = m.input("a", width=8)
    b = m.input("b", width=8)
    sub = m.input("sub", width=1)
    y = m.instance(addsub, name="u_addsub", clk=clk, rst=rst, a=a, b=b, sub=sub).read()
    m.output("res", y[0])                  # lane0 = res
    m.output("eqb", y[1][7:8])             # lane1 的 eq 位（位序由 tb 校验，错了会 FAIL 再翻）


@testbench
def tb(t: Tb) -> None:
    t.clock("clk")
    t.reset("rst", cycles_asserted=2, cycles_deasserted=1)
    t.drive("a", 200, at=4)
    t.drive("b", 56, at=4)
    t.drive("sub", 0, at=4)
    t.expect("res", 0, at=6)      # 200+56=256 → 8bit 回绕 = 0
    t.expect("eqb", 0, at=6)
    t.drive("a", 10, at=8)
    t.drive("b", 10, at=8)
    t.drive("sub", 0, at=8)
    t.expect("res", 20, at=10)
    t.expect("eqb", 1, at=10)
    t.drive("a", 250, at=12)
    t.drive("b", 10, at=12)
    t.drive("sub", 1, at=12)
    t.expect("res", 240, at=14)
    t.expect("eqb", 0, at=14)
    t.timeout(100)
    t.finish(at=60)

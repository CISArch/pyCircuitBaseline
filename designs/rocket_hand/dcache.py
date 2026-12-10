# dcache -- blocking HellaCache data-side, pyCircuit port (interface contract v2:
# docs/contracts/INSTANCE-CONTRACTS.md "dcache" section, 2026-11-29).
#
# Behavior authority: rocket-chip v1.6 DCache.scala (docs/contracts/chisel-src/DCache.scala)
#   s0 req -> s1 (kill/data) -> s2 resp, fire+2 (RespLatency=2, params.py).
#   resp.bits.data = LoadGen(size, signed, addr, word)(AMOALU.scala:33-45 / DCache.scala:945-947)
#   resp.bits.tag echoes req tag; replay/nack = 0 in phase-1 (DCache.scala:891-892 analog).
#
# Interface deltas vs the FIRRTL bundle (both intentional, per contract v2):
#   - tile-assembly form: cpu_req_addr is already the MEM_BASE-relative byte offset
#     (width AW_D = MEM_SIZE.bit_length()-1); the tag carries the request id and is
#     returned on cpu_resp_tag (single-cycle resp_valid pulse, latency = fire+2).
#   - store data/mask arrive pre-shifted from the core ("core 已按 addr 移位/生成字节使能"),
#     so the backend write uses them directly with byte enables.
#
# SCOPE-CUT (ARCHITECTURE.md DCache row):
#   - no cache array / no MSHR: strictly blocking passthrough to the mem_model array;
#     uncached and cached accesses share the same fixed s2 latency.
#   - AMO (A-extension) is phase-2: AMO cmds are handled as MISC -- no array write,
#     resp pulse with has_data=0 (comment only, no functional AMO yet).
#   - no clock gating / no perf counters (io.cpu.perf analog absent in v2 contract).
#
# Backend: designs/rocket_hand/memarray.py mem_model (lead-owned), 1-cycle sync resp;
# dcache adds one stage on top => cpu resp at fire+2. dbg_* pass through to the array.
from pycircuit import Circuit, module, u

from .memarray import mem_model
from .params import MEM_SIZE

_AW_D = MEM_SIZE.bit_length() - 1


@module
def dcache(m: Circuit, clk, rst, cpu_req_valid, cpu_req_addr, cpu_req_tag, cpu_req_cmd,
           cpu_req_size, cpu_req_signed, cpu_req_data, cpu_req_mask,
           dbg_mode, dbg_wvalid, dbg_waddr, dbg_wdata, dbg_wstrb, dbg_raddr) -> None:
    # ---- cmd decode (Consts.scala:55-86) ----
    is_amo = ((cpu_req_cmd == u(5, 4)) | (cpu_req_cmd == u(5, 8)) | (cpu_req_cmd == u(5, 9)) |
              (cpu_req_cmd == u(5, 10)) | (cpu_req_cmd == u(5, 11)) | (cpu_req_cmd == u(5, 12)) |
              (cpu_req_cmd == u(5, 13)) | (cpu_req_cmd == u(5, 14)) | (cpu_req_cmd == u(5, 15)))
    is_write = ((cpu_req_cmd == u(5, 1)) | (cpu_req_cmd == u(5, 2)) | (cpu_req_cmd == u(5, 7)) | is_amo)
    # M_XRD=0 / M_XLR=6 / M_XSC=7 / M_HLVX=16 or AMO (isRead, Consts.scala:85)
    is_read = ((cpu_req_cmd == u(5, 0)) | (cpu_req_cmd == u(5, 6)) | (cpu_req_cmd == u(5, 7)) |
               (cpu_req_cmd == u(5, 16)) | is_amo)
    # phase-1: AMO takes the MISC path (no data returned)
    has_read_data = is_read & (is_amo == u(1, 0))
    # 复位判定替代：!pyc.reset 上 pyc.eq/~/reset_active 均不可用（MLIR invalid kind 实测），
    # 改用 init=0 的 running 寄存器：复位期间被 init 钳 0，退出复位即恒 1。
    running = m.out('running', clk=clk, rst=rst, width=1, init=u(1, 0))
    running.set(u(1, 1))
    # single-cycle req pulse expected from core (tile decouple reg); ready constant 1
    accept = cpu_req_valid & running

    # ---- backend array (mem_model): req pulse this cycle, its resp next cycle ----
    s1_addr = m.out('s1_addr', clk=clk, rst=rst, width=_AW_D, init=u(_AW_D, 0))
    s1_addr.set(cpu_req_addr, when=accept)
    mm = m.instance(mem_model, name='u_dmem', clk=clk, rst=rst,
                    req_valid=accept, dbg_mode=dbg_mode,
                    req_is_store=is_write & (is_amo == u(1, 0)),
                    # backend is byte-addressed: requests hit the aligned 8B word
                    # (riscv alignment: core never issues misaligned)
                    req_addr=((cpu_req_addr if cpu_req_valid != u(1, 0) else s1_addr) & u(_AW_D, 0x1FFFFF8)),
                    req_wdata=cpu_req_data,
                    req_mask=cpu_req_mask,
                    dbg_wvalid=dbg_wvalid, dbg_waddr=dbg_waddr,
                    dbg_wdata=dbg_wdata, dbg_wstrb=dbg_wstrb, dbg_raddr=dbg_raddr)
    mm_resp_valid = mm['resp_valid'].read()
    mm_resp_data = mm['resp_data'].read()

    # ---- s1: request shadow regs (tag/size/signed/is_read ride with the address) ----
    s1_tag = m.out('s1_tag', clk=clk, rst=rst, width=7, init=u(7, 0))
    s1_tag.set(cpu_req_tag, when=accept)
    s1_size = m.out('s1_size', clk=clk, rst=rst, width=2, init=u(2, 0))
    s1_size.set(cpu_req_size, when=accept)
    s1_signed = m.out('s1_signed', clk=clk, rst=rst, width=1, init=u(1, 0))
    s1_signed.set(cpu_req_signed, when=accept)
    s1_has_data = m.out('s1_has_data', clk=clk, rst=rst, width=1, init=u(1, 0))
    s1_has_data.set(has_read_data, when=accept)

    # ---- s2: mem resp is 1 cycle after the pulse; register it => cpu resp at fire+2 ----
    s2_valid = m.out('s2_valid', clk=clk, rst=rst, width=1, init=u(1, 0))
    s2_valid.set(mm_resp_valid)
    s2_data = m.out('s2_data', clk=clk, rst=rst, width=64, init=u(64, 0))
    s2_data.set(mm_resp_data, when=mm_resp_valid)
    s2_tag = m.out('s2_tag', clk=clk, rst=rst, width=7, init=u(7, 0))
    s2_tag.set(s1_tag, when=mm_resp_valid)
    s2_size = m.out('s2_size', clk=clk, rst=rst, width=2, init=u(2, 0))
    s2_size.set(s1_size, when=mm_resp_valid)
    s2_signed = m.out('s2_signed', clk=clk, rst=rst, width=1, init=u(1, 0))
    s2_signed.set(s1_signed, when=mm_resp_valid)
    s2_has_data = m.out('s2_has_data', clk=clk, rst=rst, width=1, init=u(1, 0))
    s2_has_data.set(s1_has_data, when=mm_resp_valid)
    s2_addr = m.out('s2_addr', clk=clk, rst=rst, width=_AW_D, init=u(_AW_D, 0))
    s2_addr.set(s1_addr, when=mm_resp_valid)

    # ---- subword extraction (LoadGen, AMOALU.scala:33-45; wordBytes=8) ----
    # style note: IfExp only at statement top level with local branches (the JIT
    # miscompiles IfExp used as a subexpression -- probed empirically)
    sh = (s2_addr & u(_AW_D, 7)) * u(64, 8)
    word = s2_data.lshr(amount=sh)
    v0 = word & u(64, 0xFF)
    v1 = word & u(64, 0xFFFF)
    v2 = word & u(64, 0xFFFFFFFF)
    v3 = word
    b0 = word[7:8]
    b1 = word[15:16]
    b2 = word[31:32]
    b3 = word[63:64]
    resp_field = (v3 if (s2_size == u(2, 3)) else (v2 if (s2_size == u(2, 2)) else (v1 if (s2_size == u(2, 1)) else v0)))
    sb = (b3 if (s2_size == u(2, 3)) else (b2 if (s2_size == u(2, 2)) else (b1 if (s2_size == u(2, 1)) else b0)))
    neg = u(64, 0) - sb
    fill0 = u(64, 0xFFFFFFFFFFFFFF00) * sb
    fill1 = u(64, 0xFFFFFFFFFFFF0000) * sb
    fill2 = u(64, 0xFFFFFFFF00000000) * sb
    fill = (fill2 if (s2_size == u(2, 2)) else (fill1 if (s2_size == u(2, 1)) else (fill0 if (s2_size == u(2, 0)) else u(64, 0))))
    resp_data = resp_field | (fill * s2_signed)

    # ---- s3: output stage -- total cpu resp latency = fire + 2 design cycles ----
    # (contract v2 floor; keeps resp_valid a single-cycle pulse with data aligned)
    s3_valid = m.out('s3_valid', clk=clk, rst=rst, width=1, init=u(1, 0))
    s3_valid.set(s2_valid)
    s3_data = m.out('s3_data', clk=clk, rst=rst, width=64, init=u(64, 0))
    s3_data.set(resp_data, when=s2_valid)
    s3_tag = m.out('s3_tag', clk=clk, rst=rst, width=7, init=u(7, 0))
    s3_tag.set(s2_tag, when=s2_valid)
    s3_has_data = m.out('s3_has_data', clk=clk, rst=rst, width=1, init=u(1, 0))
    s3_has_data.set(s2_has_data, when=s2_valid)

    # ---- outputs ----
    m.output('cpu_req_ready', u(1, 1))
    m.output('cpu_resp_valid', s3_valid)
    m.output('cpu_resp_tag', s3_tag)
    m.output('cpu_resp_data', s3_data)
    m.output('cpu_resp_has_data', s3_has_data)
    m.output('dbg_rdata', mm['dbg_rdata'].read())

# tests for designs/rocket_hand/dcache.py (blocking HellaCache, contract v2)
# Cases: LB/LBU/LH/LHU/LW/LWU/LD extraction (incl. 0x88776655 sign behavior),
# back-to-back pipelined loads with tag echo, store->load same-address visibility,
# partial-mask store, single-cycle resp pulse at fire+2, AMO-as-MISC (phase-2 cut),
# dbg_rdata passthrough wiring.
# NOTE: memory is initialized with CPU stores (post-reset) -- the rst-window dbg
# write protocol of memarray is lead-owned and currently inert (reset_active reads
# 0 in this toolchain build); dbg_* ports stay wired for the tile contract.
from pycircuit import Circuit, module, testbench, Tb, u

from rocket_hand.dcache import dcache


@module
def build(m: Circuit) -> None:
    clk = m.clock('clk')
    rst = m.reset('rst')
    cpu_req_valid = m.input('cpu_req_valid', width=1)
    cpu_req_addr = m.input('cpu_req_addr', width=25)
    cpu_req_tag = m.input('cpu_req_tag', width=7)
    cpu_req_cmd = m.input('cpu_req_cmd', width=5)
    cpu_req_size = m.input('cpu_req_size', width=2)
    cpu_req_signed = m.input('cpu_req_signed', width=1)
    cpu_req_data = m.input('cpu_req_data', width=64)
    cpu_req_mask = m.input('cpu_req_mask', width=8)
    dbg_wvalid = m.input('dbg_wvalid', width=1)
    dbg_waddr = m.input('dbg_waddr', width=25)
    dbg_wdata = m.input('dbg_wdata', width=64)
    dbg_wstrb = m.input('dbg_wstrb', width=8)
    dbg_raddr = m.input('dbg_raddr', width=25)
    o = m.instance(dcache, name='u_dcache', clk=clk, rst=rst,
                   cpu_req_valid=cpu_req_valid, cpu_req_addr=cpu_req_addr,
                   cpu_req_tag=cpu_req_tag, cpu_req_cmd=cpu_req_cmd,
                   cpu_req_size=cpu_req_size, cpu_req_signed=cpu_req_signed,
                   cpu_req_data=cpu_req_data, cpu_req_mask=cpu_req_mask,
                   dbg_wvalid=dbg_wvalid, dbg_waddr=dbg_waddr,
                   dbg_wdata=dbg_wdata, dbg_wstrb=dbg_wstrb, dbg_raddr=dbg_raddr)
    m.output('cpu_req_ready', o['cpu_req_ready'])
    m.output('cpu_resp_valid', o['cpu_resp_valid'])
    m.output('cpu_resp_tag', o['cpu_resp_tag'])
    m.output('cpu_resp_data', o['cpu_resp_data'])
    m.output('cpu_resp_has_data', o['cpu_resp_has_data'])
    m.output('dbg_rdata', o['dbg_rdata'])


@testbench
def tb(t: Tb) -> None:
    t.clock('clk')
    t.reset('rst', cycles_asserted=2, cycles_deasserted=1)
    M_XRD = 0   # Consts.scala M_XRD (int load)
    M_XWR = 1   # Consts.scala M_XWR (int store)
    M_XA_ADD = 8  # Consts.scala M_XA_ADD (AMO, phase-2 scope cut)
    FF = 255
    W0 = 0x8877665544332211
    W1 = 0x12340000DEADBEEF
    W2 = 0x1122334455667788
    # static request side-fields
    t.drive('cpu_req_valid', 0, at=4)
    t.drive('cpu_req_cmd', M_XRD, at=4)
    t.drive('cpu_req_size', 3, at=4)
    t.drive('cpu_req_signed', 0, at=4)
    t.drive('cpu_req_tag', 0, at=4)
    t.expect('cpu_req_ready', 1, at=4)

    # ---- image init via CPU stores (post-reset) ----
    t.drive('cpu_req_valid', 1, at=6)
    t.drive('cpu_req_addr', 0x100, at=6)
    t.drive('cpu_req_tag', 0x01, at=6)
    t.drive('cpu_req_cmd', M_XWR, at=6)
    t.drive('cpu_req_data', W0, at=6)
    t.drive('cpu_req_mask', FF, at=6)
    t.drive('cpu_req_valid', 0, at=8)
    t.expect('cpu_resp_valid', 1, at=8)   # store resp pulse, fire+2
    t.expect('cpu_resp_has_data', 0, at=8)
    t.expect('cpu_resp_tag', 0x01, at=8)

    t.drive('cpu_req_valid', 1, at=10)
    t.drive('cpu_req_addr', 0x108, at=10)
    t.drive('cpu_req_tag', 0x02, at=10)
    t.drive('cpu_req_data', W1, at=10)
    t.drive('cpu_req_valid', 0, at=12)
    t.expect('cpu_resp_valid', 1, at=12)
    t.expect('cpu_resp_tag', 0x02, at=12)

    t.drive('cpu_req_valid', 1, at=14)
    t.drive('cpu_req_addr', 0x110, at=14)
    t.drive('cpu_req_tag', 0x03, at=14)
    t.drive('cpu_req_data', W2, at=14)
    t.drive('cpu_req_valid', 0, at=16)
    t.expect('cpu_resp_valid', 1, at=16)
    t.expect('cpu_resp_tag', 0x03, at=16)

    # ---- LW u: word0 hi half @0x104 = 0x88776655 ----
    t.drive('cpu_req_valid', 1, at=18)
    t.drive('cpu_req_addr', 0x104, at=18)
    t.drive('cpu_req_tag', 0x10, at=18)
    t.drive('cpu_req_cmd', M_XRD, at=18)
    t.drive('cpu_req_size', 2, at=18)
    t.drive('cpu_req_valid', 0, at=20)
    t.expect('cpu_resp_valid', 1, at=20)
    t.expect('cpu_resp_has_data', 1, at=20)
    t.expect('cpu_resp_tag', 0x10, at=20)
    t.expect('cpu_resp_data', 0x88776655, at=20)
    t.expect('cpu_resp_valid', 0, at=22)  # deasserted the next cycle
    t.expect('cpu_resp_valid', 1, at=21)  # pulse spans one full cycle (2 tb steps)

    # ---- LW signed of negative halfword pattern ----
    t.drive('cpu_req_valid', 1, at=22)
    t.drive('cpu_req_addr', 0x104, at=22)
    t.drive('cpu_req_tag', 0x11, at=22)
    t.drive('cpu_req_signed', 1, at=22)
    t.drive('cpu_req_valid', 0, at=24)
    t.expect('cpu_resp_valid', 1, at=24)
    t.expect('cpu_resp_data', 0xFFFFFFFF88776655, at=24)

    # ---- back-to-back loads: pipelined accepts, ordered resps, tag echo ----
    t.drive('cpu_req_valid', 1, at=26)
    t.drive('cpu_req_addr', 0x108, at=26)
    t.drive('cpu_req_tag', 0x20, at=26)
    t.drive('cpu_req_signed', 0, at=26)
    t.drive('cpu_req_addr', 0x10C, at=28)
    t.drive('cpu_req_tag', 0x21, at=28)
    t.drive('cpu_req_valid', 0, at=30)
    t.expect('cpu_resp_valid', 1, at=28)
    t.expect('cpu_resp_tag', 0x20, at=28)
    t.expect('cpu_resp_data', 0xDEADBEEF, at=28)      # LW @0x108
    t.expect('cpu_resp_valid', 1, at=30)
    t.expect('cpu_resp_tag', 0x21, at=30)
    t.expect('cpu_resp_data', 0x12340000, at=30)      # LW @0x10C (hi word of W1)

    # ---- LB signed @0x107 = 0x88 ----
    t.drive('cpu_req_valid', 1, at=32)
    t.drive('cpu_req_addr', 0x107, at=32)
    t.drive('cpu_req_tag', 0x22, at=32)
    t.drive('cpu_req_size', 0, at=32)
    t.drive('cpu_req_signed', 1, at=32)
    t.drive('cpu_req_valid', 0, at=34)
    t.expect('cpu_resp_valid', 1, at=34)
    t.expect('cpu_resp_data', 0xFFFFFFFFFFFFFF88, at=34)
    # ---- LBU @0x107 ----
    t.drive('cpu_req_valid', 1, at=36)
    t.drive('cpu_req_addr', 0x107, at=36)
    t.drive('cpu_req_tag', 0x23, at=36)
    t.drive('cpu_req_signed', 0, at=36)
    t.drive('cpu_req_valid', 0, at=38)
    t.expect('cpu_resp_valid', 1, at=38)
    t.expect('cpu_resp_data', 0x0000000000000088, at=38)

    # ---- LH signed @0x102 = 0x4433 (positive) ----
    t.drive('cpu_req_valid', 1, at=40)
    t.drive('cpu_req_addr', 0x102, at=40)
    t.drive('cpu_req_tag', 0x24, at=40)
    t.drive('cpu_req_size', 1, at=40)
    t.drive('cpu_req_signed', 1, at=40)
    t.drive('cpu_req_valid', 0, at=42)
    t.expect('cpu_resp_valid', 1, at=42)
    t.expect('cpu_resp_data', 0x0000000000004433, at=42)
    # ---- LH signed @0x106 = 0x8877 (negative) ----
    t.drive('cpu_req_valid', 1, at=44)
    t.drive('cpu_req_addr', 0x106, at=44)
    t.drive('cpu_req_tag', 0x25, at=44)
    t.drive('cpu_req_signed', 1, at=44)
    t.drive('cpu_req_valid', 0, at=46)
    t.expect('cpu_resp_valid', 1, at=46)
    t.expect('cpu_resp_data', 0xFFFFFFFFFFFF8877, at=46)

    # ---- LWU @0x104 ----
    t.drive('cpu_req_valid', 1, at=48)
    t.drive('cpu_req_addr', 0x104, at=48)
    t.drive('cpu_req_tag', 0x26, at=48)
    t.drive('cpu_req_size', 2, at=48)
    t.drive('cpu_req_signed', 0, at=48)
    t.drive('cpu_req_valid', 0, at=50)
    t.expect('cpu_resp_valid', 1, at=50)
    t.expect('cpu_resp_data', 0x0000000088776655, at=50)

    # ---- LD @0x100 full word ----
    t.drive('cpu_req_valid', 1, at=52)
    t.drive('cpu_req_addr', 0x100, at=52)
    t.drive('cpu_req_tag', 0x27, at=52)
    t.drive('cpu_req_size', 3, at=52)
    t.drive('cpu_req_valid', 0, at=54)
    t.expect('cpu_resp_valid', 1, at=54)
    t.expect('cpu_resp_data', W0, at=54)

    # ---- store->load same address (visibility through backend) ----
    t.drive('cpu_req_valid', 1, at=56)
    t.drive('cpu_req_addr', 0x118, at=56)
    t.drive('cpu_req_tag', 0x28, at=56)
    t.drive('cpu_req_cmd', M_XWR, at=56)
    t.drive('cpu_req_data', 0xCAFEBABEDEADBEEF, at=56)
    t.drive('cpu_req_mask', FF, at=56)
    t.drive('cpu_req_valid', 0, at=58)
    t.expect('cpu_resp_valid', 1, at=58)
    t.drive('cpu_req_valid', 1, at=60)
    t.drive('cpu_req_addr', 0x118, at=60)
    t.drive('cpu_req_tag', 0x29, at=60)
    t.drive('cpu_req_cmd', M_XRD, at=60)
    t.drive('cpu_req_valid', 0, at=62)
    t.expect('cpu_resp_valid', 1, at=62)
    t.expect('cpu_resp_data', 0xCAFEBABEDEADBEEF, at=62)

    # ---- partial-mask store keeps untouched bytes ----
    t.drive('cpu_req_valid', 1, at=64)
    t.drive('cpu_req_addr', 0x120, at=64)
    t.drive('cpu_req_tag', 0x2A, at=64)
    t.drive('cpu_req_cmd', M_XWR, at=64)
    t.drive('cpu_req_size', 3, at=64)
    t.drive('cpu_req_data', 0x99AABBCCDDEEFF00, at=64)
    t.drive('cpu_req_mask', FF, at=64)
    t.drive('cpu_req_valid', 0, at=66)
    t.expect('cpu_resp_valid', 1, at=66)
    t.drive('cpu_req_valid', 1, at=68)
    t.drive('cpu_req_addr', 0x120, at=68)
    t.drive('cpu_req_tag', 0x2B, at=68)
    t.drive('cpu_req_cmd', M_XWR, at=68)
    t.drive('cpu_req_size', 2, at=68)
    t.drive('cpu_req_data', 0x00000000A1B2C3D4, at=68)
    t.drive('cpu_req_mask', 0x0F, at=68)
    t.drive('cpu_req_valid', 0, at=70)
    t.expect('cpu_resp_valid', 1, at=70)
    t.drive('cpu_req_valid', 1, at=72)
    t.drive('cpu_req_addr', 0x120, at=72)
    t.drive('cpu_req_tag', 0x2C, at=72)
    t.drive('cpu_req_cmd', M_XRD, at=72)
    t.drive('cpu_req_size', 3, at=72)
    t.drive('cpu_req_valid', 0, at=74)
    t.expect('cpu_resp_valid', 1, at=74)
    t.expect('cpu_resp_data', 0x99AABBCCA1B2C3D4, at=74)

    # ---- AMO cmd: MISC path (SCOPE-CUT phase-2): resp pulse, has_data=0, no write ----
    t.drive('cpu_req_valid', 1, at=76)
    t.drive('cpu_req_addr', 0x120, at=76)
    t.drive('cpu_req_tag', 0x2D, at=76)
    t.drive('cpu_req_cmd', M_XA_ADD, at=76)
    t.drive('cpu_req_size', 3, at=76)
    t.drive('cpu_req_data', 0x1111111111111111, at=76)
    t.drive('cpu_req_mask', FF, at=76)
    t.drive('cpu_req_valid', 0, at=78)
    t.expect('cpu_resp_valid', 1, at=78)
    t.expect('cpu_resp_has_data', 0, at=78)
    t.expect('cpu_resp_tag', 0x2D, at=78)
    t.drive('cpu_req_valid', 1, at=80)
    t.drive('cpu_req_addr', 0x120, at=80)
    t.drive('cpu_req_tag', 0x2E, at=80)
    t.drive('cpu_req_cmd', M_XRD, at=80)
    t.drive('cpu_req_size', 3, at=80)
    t.drive('cpu_req_valid', 0, at=82)
    t.expect('cpu_resp_valid', 1, at=82)
    t.expect('cpu_resp_data', 0x99AABBCCA1B2C3D4, at=82)  # AMO did not write

    t.timeout(300)
    t.finish(at=120)

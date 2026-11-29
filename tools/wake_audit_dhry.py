#!/usr/bin/env python3
# wake 审计 v3：直接从 lanes/entries 数组字面量提取（不依赖外层结构）
import re, glob

files = glob.glob('/home/lidongzhe/pycircuit-workspace/pycircuit-rocketchip/build/soc_dhry_hier/device/cpp/soc_dhry_hier__*/soc_dhry_hier__*.cpp')
s = open(files[0]).read()

i = s.find('_pyc_fused_wake_reg_loop_0')
seg = s[i:i+6000]

# lanes = {a, b, c, ...}（第一个 {{...}} 内）
ml = re.search(r'\{\{\{([0-9u, ]+)\}\}', seg)
lanes = [int(x.strip().rstrip('u')) for x in ml.group(1).split(',')]

# entries = {{...}, {...}} 的 {w, mk} 对
pairs = re.findall(r'\{(\d+)u, (0x[0-9A-Fa-f]+)ull\}', seg)
entries = [(int(w), int(mk, 16)) for w, mk in pairs]

regs = {}
for mm in re.finditer(r'reg\.addReg<(\d+)>\(reg_path\("([^"]+)"\)[^;]*?lane_pending\((\d+)u\)', s):
    regs[int(mm.group(3))] = mm.group(2)

print(f'lanes {len(lanes)} entries {len(entries)}')
seen = set()
for lane in range(len(lanes)):
    idx = lanes[lane]
    w, mk = entries[idx] if idx < len(entries) else (-1, 0)
    name = regs.get(lane, '?')
    key = (w, mk, name)
    if key in seen:
        continue
    seen.add(key)
    print(f'lane {lane:3d} {name:24s} -> word {w} mask 0x{mk:X}')

import re
import os

root = "/home/lidongzhe/pycircuit-workspace/pyCircuit-monitor/baselines/pyCircuitBaseline/designs/rv32_benchmarks/riscv_tests"
out = "/home/lidongzhe/pycircuit-workspace/pyCircuit-monitor/baselines/pyCircuitBaseline/designs/rocket_hand/programs/bench/dataset"
os.makedirs(out, exist_ok=True)


def arrs(path):
    text = open(path).read()
    res = {}
    for m in re.finditer(r"(?:type|int)\s+(\w+)\s*\[\w+\]\s*=\s*\{([^}]*)\}", text):
        name = m.group(1)
        vals = [int(x.strip()) for x in m.group(2).split(",") if x.strip()]
        res[name] = vals
    return res


def fmt(name, vals):
    lines = []
    for i in range(0, len(vals), 16):
        lines.append("  " + ", ".join(str(v) for v in vals[i:i + 16]) + ",")
    return "int " + name + "[DATA_SIZE] = {\n" + "\n".join(lines) + "\n};\n"


q = arrs(root + "/qsort/dataset1.h")
inp = q["input_data"][:2048]
ver = sorted(inp)
with open(out + "/qsort_dataset1.h", "w") as f:
    f.write("// soc_vn port dataset: first 2048 upstream inputs; reference = sorted(input).\n")
    f.write("#define DATA_SIZE 2048\n\n")
    f.write("/* included after '#define type int' in qsort_main.c */\n")
    f.write("type input_data[DATA_SIZE] =\n{\n" + ", ".join(str(v) for v in inp) + "\n};\n\n")
    f.write("type verify_data[DATA_SIZE] =\n{\n" + ", ".join(str(v) for v in ver) + "\n};\n")

m = arrs(root + "/median/dataset1.h")
inp = m["input_data"][:1024]
n = len(inp)
ver = [0] * n
ver[0] = 0
ver[n - 1] = 0
for i in range(1, n - 1):
    A, B, C = inp[i - 1], inp[i], inp[i + 1]
    if A < B:
        ver[i] = B if B < C else (A if C < A else C)
    else:
        ver[i] = A if A < C else (B if C < B else C)
with open(out + "/median_dataset1.h", "w") as f:
    f.write("// soc_vn port dataset: first 1024 upstream inputs; reference = median filter applied on target semantics.\n")
    f.write("#define DATA_SIZE 1024\n\n")
    f.write(fmt("input_data", inp))
    f.write("\n")
    f.write(fmt("verify_data", ver))

mu = arrs(root + "/multiply/dataset1.h")
a = mu["input_data1"][:1024]
b = mu["input_data2"][:1024]
v = mu["verify_data"][:1024]
assert all(v[i] == a[i] * b[i] for i in range(1024)), "upstream verify not elementwise?"
with open(out + "/multiply_dataset1.h", "w") as f:
    f.write("// soc_vn port dataset: first 1024 upstream tuples (element-wise product).\n")
    f.write("#define DATA_SIZE 1024\n\n")
    f.write(fmt("input_data1", a))
    f.write("\n")
    f.write(fmt("input_data2", b))
    f.write("\n")
    f.write(fmt("verify_data", v))

print("generated:", sorted(os.listdir(out)))

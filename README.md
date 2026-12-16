# pyCircuitBaseline

pyCircuit **测试基线库**——基于 pyCircuit DSL 的 RISC-V CPU 核基线集合。
设计模型、手写/官方参考、对拍与性能工具、测试与文档在一个仓库里版本化，
可独立复用与独立演进。

## Core 一览

| baseline | 流水线 / ISA | 说明 |
|---|---|---|
| ibex_small | 2-stage / RV32IMC\_Zicsr | lowRISC Ibex small 配置的 pyCircuit 实现 |
| ibex_maxperf | 3-stage + WB / RV32IMC\_Zicsr | Ibex maxperf 配置 |
| cv32e40p | 4-stage + OBI / RV32IMC\_Zicsr | OpenHW CV32E40P 配置 |
| rocketchip | 单周期 / RV64IMA+Zicsr | von Neumann 真内存核；riscv-tests 合规 85 PASS / 1 skip；手写实现在 `designs/rocket_hand/`，`designs/rocket/` 为 fir2pyc 生成入口（P3） |
| boom | imported (fir2pyc) / RV64 | imported BOOM (MediumBoomTrim) via fir2pyc / RV64 / Dhrystone tohost |

每个 core 目录（`designs/<core>/`）包含：pyCircuit 设计（`build()`
入口）、手写/官方参考、tb、programs 与该核的对拍/性能工具。

## 目录结构

```
pyCircuitBaseline/
├── third_party/                 # git submodule（只读引用，不改内容）
│   ├── fir2pyc/                # .fir → pyc textual MLIR 导入器
│   ├── rocketchip/             # Chisel → FIRRTL 3.3.0 可复现生成入口（make fir）
│   └── benchmarks/             # RV32/RV64 基准镜像源（master 分支）
├── designs/                     # 各 core 的 pyCircuit 设计 + tb + programs + tools
│   ├── ibex_small/             # 2-stage RV32IMC_Zicsr
│   ├── ibex_maxperf/           # 3-stage + WB RV32IMC_Zicsr
│   ├── cv32e40p/               # 4-stage + OBI RV32IMC_Zicsr
│   ├── rv32_benchmarks/        # RV32IMC 自校验基准镜像（CoreMark/mm/multiply/qsort/median）
│   ├── rocket/                 # 【生成入口】由 fir2pyc 从 third_party/rocketchip 生成；
│   │                           #   当前仅 README.md + spec.json 契约（P3 落地生成）
│   ├── rocket_hand/            # 【手写实现】rocketchip：单周期 RV64IMA+Zicsr；本期构建走这里
│   └── boom/                   # imported BOOM（fir2pyc 导入，Dhrystone tohost）
├── flows/
│   ├── scripts/run_*.sh        # 各 core 的生成/编译/对拍/性能入口
│   └── tools/                  # verify_* 对拍器 + summarize_* 性能汇总器
├── tests/                       # pytest 测试（core 模块 / 契约 verifier / 等价）
├── docs/                        # repo-layout.md（分层）+ baselines/（入口、总览、core 报告）
├── compiler-deps/               # 对 pyCircuit 编译器的改动参考
├── workload/                    # rocketchip 的 C++ driver 集合与镜像
├── tools/                       # check_submodules.py + 调度审计工具
└── README.md / AGENTS.md / Makefile / pyproject.toml
```

分层职责与子模块的完整说明见 [`docs/repo-layout.md`](docs/repo-layout.md)。

## 克隆（必须 `--recursive`）

`third_party/` 下三个上游都是 git submodule，gitlink 已入库：

| 子模块 | URL | branch |
|---|---|---|
| `third_party/fir2pyc` | https://github.com/CISArch/fir2pyc.git | `main` |
| `third_party/rocketchip` | https://github.com/CISArch/rocketchip.git | `main` |
| `third_party/benchmarks` | https://github.com/CISArch/pycircuit-benchmarks.git | `master` |

```bash
git clone --recursive https://github.com/CISArch/pyCircuitBaseline.git
# 已克隆但子模块为空时
git submodule update --init --recursive
```

不递归克隆会得到空的 `third_party/*`，`make check` 会失败并打印上面的修复命令
（`make check-submodules` 可单独检查）。

## 依赖

- **Python ≥ 3.10**：`flows/tools/*` 使用 `zip(strict=True)`。Makefile 自动
  探测 `python3.12` → `python3.11` → `python3.10`，可用 `PY=<path>` 覆盖；
  `make venv-test` 会自动建 `.venv` 装 pytest。
- **python3.11**：`third_party/fir2pyc` 依赖 `circt`，而 `circt` 只装在 3.11。
  `make check` 只告警不阻塞（当前构建不经过 fir2pyc）。
- **`FIRTOOL` 指向 firtool 1.62.0**：fir2pyc 的 `emit` 内部调
  `firtool --parse-only`。同样只告警不阻塞，P3 接入生成入口后才成硬依赖。
- **pyCircuit 编译器工具链**（运行/对拍/编译时需要，本库不含）：
  `pycc` + `pycircuit` Python 包 + runtime C++ 头。

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit   # 需含 compiler/frontend + build/bin/pycc + install/include/cpp
# 或直接指定
export PYCC=/path/to/pycc
```

`flows/scripts/lib.sh` 解析顺序：`PYCC` → `PYC_COMPILER_ROOT` →
`PYC_TOOLCHAIN_ROOT` → 本库本地 build 目录 → PATH 中的 `pycc`。

## 快速开始

```bash
# 1. 语法与纯 Python 工具自检（不需要编译器）
make check

# 2. 跑 pytest（纯 Python 部分；pycc 依赖用例自动 skip）
make venv-test

# 3. 指向已构建的 pyCircuit 编译器
export PYC_COMPILER_ROOT=/path/to/pyCircuit

# 4. 跑一颗 core 的生成/编译/对拍（Ibex-small 例）
make run PYC_IBEX_PROGRAM=rv32i_smoke

# 5. 跑契约 verifier 的 pytest（需要 pycc）
make test-contract
```

### rocketchip 入口

本期这些入口全部走手写实现 `designs/rocket_hand/`（构建流水线未改）。

```bash
# 官方 riscv-tests 合规套件（rv64ui/rv64um/rv64ua，需 riscv-tests checkout 与交叉 gcc）
RISCV_TESTS_DIR=/path/to/riscv-tests RISCV_GCC=riscv64-unknown-elf-gcc \
  flows/scripts/run_soc_vn_compliance.sh

# Dhrystone 基准（构建镜像 + 运行 + 全局变量判定）
flows/scripts/run_soc_vn_dhrystone.sh

# 双后端 Dhrystone case（同一镜像先 C++ 后 Verilator，输出 AUTO_PERF_RESULT）
flows/scripts/run_soc_vn_case.sh
```

### boom 入口

```bash
# imported BOOM（fir2pyc 导入）：fir→MLIR→C++→g++→Dhrystone（tohost 判定）
# 工具链环境（PYCC / FIR2PYC_ROOT / STATE_LOOP_FLAG）见 docs/baselines/boom.md
flows/scripts/run_boom_dhry.sh
```

### RV32 基准（双后端）

```bash
# 构建五张 RV32IMC 自校验镜像（CoreMark/mm/multiply/qsort/median）
bash designs/rv32_benchmarks/build_bench.sh --bench all

# 同一镜像依次跑 generated C++ 与 Verilator，输出 AUTO_PERF_RESULT
flows/scripts/run_rv32_bench_case.sh --core ibex_small --bench coremark

# 跑 RV32 核必须显式指定 PYC_OPT_CORE（无默认；可选 ibex_small|ibex_maxperf|cv32e40p）；
# monitor 提测时以任务参数 PYC_OPT_CORE=cv32e40p 传入
PYC_OPT_CORE=cv32e40p flows/scripts/run_rv32_bench_case.sh --bench coremark
```

镜像仅在自身校验通过时向 0x404 写 42 并 `ebreak`；校验失败写 -1，
testbench 返回非零，case 以 `status: fail` 结束。

### Rocket SoC 基准（双后端）

```bash
# 五条基准移植为 RV64（soc_vn 64KiB RAM 布局），与 Dhrystone 共享 soc_vn 模型；
# 不带 PYC_OPT_CORE 时默认走此路径（六条 case 同 DUT）
flows/scripts/run_bench_case.sh --bench coremark
PYC_OPT_CORE=cv32e40p flows/scripts/run_bench_case.sh --bench coremark  # 显式指定时派发到 RV32 核
```

基准自检经 `main` 返回值（0 = 通过）由 start.S 编码到两个固定 halt 地址
（0x80007F00 = pass / 0x80007E00 = fail），runner 轮询 commit PC 判定；
镜像预算 text ≤ 0x7D00、data+bss ≤ 0x6E00，由 link.ld 断言守卫。

CoreMark 默认 `ITERATIONS=4`（`PYC_OPT_BENCH_ITERATIONS` 可覆盖）：10 次迭代的
镜像在 C++ 后端 60 s 预算内只能跑完约一半。

## 入口与文档

- **Makefile**：`check` / `test` / `run` / `test-contract` 等入口。
- **AGENTS.md**：库内开发规范（gate-first，语义改动落在 MLIR verifier/pass）。
- **docs/baselines/**：`overview.md`、各 core 报告（`ibex-small.md`、
  `ibex-maxperf.md`、`cv32e40p.md`、`rocketchip.md`、`boom.md`）、`c-model-profile.md`。

## License

沿用 pyCircuit 仓库的 `LICENSE`。

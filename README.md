# pycircuit-riscv-cpu-baseline

独立 CPU baseline 库 —— 从 pyCircuit 远端 `CISArch/pyCircuit` 的
**`riscv_cpu_demo_impl`** 分支（tip `f7a1020`）分离出来。它把该分支上的三颗
RISC-V core 性能 baseline 设计、手写/官方参考、对拍与性能工具、测试和文档，
整理成一个可独立复用、可独立进版的库；不再与传统 pyCircuit 编译器 monorepo
的历史和目录耦合。

## 为什么是一个单独的库

该分支在 pyCircuit monorepo 里围绕「CPU baseline」新增了大量内容，但又与
编译器本体（`compiler/`、`runtime/`）耦合。把这部分**只属于 CPU baseline**
的内容抽出来，可以让：

- 三颗 core 的设计模型、参考模型、对拍/性能入口在一个仓库里版本化；
- 作为独立依赖被其他项目 import / 复用，而不必拉下整个 pyCircuit 编译器；
- CPU baseline 的测试与文档自包含，单独演进。

## 库内容

```
pycircuit-riscv-cpu-baseline/
├── designs/baselines/           # CPU core 的 pyCircuit 设计 + 手写/官方参考 + tb + programs
│   ├── ibex_small/             # 2-stage RV32IMC_Zicsr
│   ├── ibex_maxperf/           # 3-stage + WB RV32IMC_Zicsr
│   ├── cv32e40p/               # 4-stage + OBI RV32IMC_Zicsr
│   └── soc_vn/                 # 单周期 RV64IMA+Zicsr（riscv-tests 85/86）
│   └── soc_vn/                 # 单周期 RV64IMA+Zicsr（riscv-tests 85/86）
├── flows/
│   ├── scripts/run_*.sh        # 各 core 的生成/编译/对拍/性能入口
│   └── tools/                  # verify_* 对拍器 + summarize_* 性能汇总器
├── tests/                       # pytest 测试（契约 verifier / 等价 / 性能矩阵）
├── docs/baselines/              # 入口、总览、三颗 core 报告、C-model 性能分析
├── suqi_docs/report/            # CPU baseline 复现与模型选择报告
├── compiler-deps/               # 该分支对 pyCircuit 编译器的必要改动（patch 参考）
└── README.md / AGENTS.md / Makefile / pyproject.toml
```

### 三颗 core

| baseline | 流水线 / ISA | 手写参考 | official anchor | 效率结论（handwritten/generated C++） |
|---|---|---|---|---|
| Ibex-small | 2-stage / RV32IMC_Zicsr | 独立 flat state model | lowRISC `7b5df75...`, small | **28.380×** |
| Ibex-maxperf | 3-stage + WB / RV32IMC_Zicsr | 独立 maxperf cycle profile | lowRISC `7b5df75...`, maxperf | **20.883×** |
| CV32E40P | 4-stage + OBI / RV32IMC_Zicsr | 独立 common-ISA cycle profile | OpenHW v1.8.3 `360d272...` | **17.942×** |

三颗 core 一致判断：generated C++ 尚未达到高效手写 C model 的水平（约 **18–28×**，
不是 1,000×），应作为 P0 性能问题处理。详细合同、代码位置、结果与复现命令见
`docs/baselines/`。

## 依赖：pyCircuit 编译器

本库的**设计模型**是纯 pyCircuit Python DSL，运行/对拍/编译时需要 pyCircuit
编译器工具链（`pycc` + `pycircuit` Python 包 + runtime C++ 头）。这是外部依赖，
不在本仓库内。通过环境变量指向一个已构建的 pyCircuit checkout：

```bash
export PYC_COMPILER_ROOT=/path/to/pyCircuit   # 需含 compiler/frontend + build/bin/pycc + install/include/cpp
# 或直接指定 pycc / 已安装的 python 包
export PYCC=/path/to/pycc
```

`flows/scripts/lib.sh` 会依次解析：
`PYCC`（若直接给出）→ `PYC_COMPILER_ROOT`（外置编译器 checkout）→
`PYC_TOOLCHAIN_ROOT` → 本仓库本地 build 目录 → PATH 中的 `pycc`。

> **本仓库不含编译器，需先构建 pyCircuit 工具链**（LLVM/MLIR 19）：
> `make tools`（在 pyCircuit checkout 内），并把 `PYC_COMPILER_ROOT` 指向它。

## 快速开始

```bash
# 1. 语法与纯 Python 工具自检（不需要编译器）
make check

# 2. 跑 pytest（纯 Python 部分；pycc 依赖用例自动 skip）
make venv-test       # 自动建 .venv、装 pytest 并跑；等价于 make test（系统需有 pytest）

# 3. 指向已构建的 pyCircuit 编译器
export PYC_COMPILER_ROOT=/path/to/pyCircuit

# 4. 跑一颗 core 的生成/编译/对拍（Ibex-small 例）
make run PYC_IBEX_PROGRAM=rv32i_smoke

# 5. 跑契约 verifier 的 pytest（需要 pycc）
make test-contract
```

## 环境要求

- **Python ≥ 3.10**：`flows/tools/*` 使用 `zip(strict=True)`（Python 3.10 新增）。
  `Makefile` 会自动探测 `python3.12` → `python3.11` → `python3.10` → 默认 `python3`，
  也可用 `PY=<path> make check/test` 覆盖；`make venv-test` 会用探测到的 Python
  自动建 `.venv` 装 pytest，无需手动准备环境。
- **pyCircuit 编译器**：运行/对拍时需要（见上文依赖）。

## 目录与入口

- **README.md**：本文件（总览、依赖、快速开始）。
- **AGENTS.md**：库内开发规范（gate-first，语义改动落在 MLIR verifier/pass）。
- **Makefile**：`check` / `test` / `run` / `test-contract` 等入口。
- **pyproject.toml**：把 `designs.baselines` 暴露为可 import 的 Python 包。

## 与上游分支的来源

- 上游分支：`riscv_cpu_demo_impl` @ `git@github.com:CISArch/pyCircuit.git`，tip `f7a1020e`。
- 本库从该分支 checkout 抽取，保留 `designs/baselines`、`flows/*`、`tests/*`、
  `docs/baselines/*`、`suqi_docs/report/*` 与 `compiler-deps/*`。
- 分支上与 CPU baseline 无关的部分（XiangShan 整棵树、CI、其他工具）未纳入。
- 原生寄存器堆（`designs/XiangShan-pyc/backend/regfile/`）性能入口需要完整
  XiangShan 设计树（`from top.parameters import ...`），本库仅收录该入口文件，
  其完整模型源码需在 pyCircuit checkout 的 `designs/XiangShan-pyc` 下获取。

## License

沿用 pyCircuit 仓库的 `LICENSE`（见上游）。
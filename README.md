# pyCircuitBaseline

pyCircuit **测试基线库**——基于 pyCircuit DSL 的 RISC-V CPU 核基线集合。
设计模型、手写/官方参考、对拍与性能工具、测试与文档在一个仓库里版本化，
可独立复用与独立演进。

## Core 一览

| baseline | 流水线 / ISA | 说明 |
|---|---|---|
| rocketchip | RV64IMA+Zicsr | `designs/rocket/` 为 fir2pyc 生成入口（P3）；手写实现已随 soc_vn 一并移除 |
| boom | imported (fir2pyc) / RV64 | imported BOOM (MediumBoomTrim) via fir2pyc：golden / pyCircuit C++ / pyCircuit Verilog 三模型运行 `workload/benchmarks` 的基准程序（与 Rocket 基准同一组镜像） |

每个 core 目录（`designs/<core>/`）包含：pyCircuit 设计（`build()`
入口）、手写/官方参考、tb、programs 与该核的对拍/性能工具。

## 目录结构

```
pyCircuitBaseline/
（子模块已分别放入 flows/、designs/rocket/、workload/；见下方说明）
│   ├── fir2pyc/                # .fir → pyc textual MLIR 导入器
│   ├── rocketchip/             # Chisel → FIRRTL 3.3.0 可复现生成入口（make fir）
│   └── benchmarks/             # RV32/RV64 基准镜像源（master 分支）
├── designs/                     # 各 core 的 pyCircuit 设计 + tb + programs + tools
│   ├── rocket/                 # 【生成入口】由 flows/fir2pyc 从 designs/rocket/rocketchip 生成；
│   │                           #   当前仅 README.md + spec.json 契约（P3 落地生成）
│   └── boom/                   # imported BOOM（fir2pyc 导入；golden / C++ / Verilog 模型与程序套件）；patches/ = 旧工具链补丁
├── flows/
│   ├── scripts/run_*.sh        # 各 core 的生成/编译/对拍/性能入口
│   └── tools/                  # verify_* 对拍器 + summarize_* 性能汇总器
├── tests/                       # pytest 测试（core 模块 / 契约 verifier / 等价）
├── docs/                        # repo-layout.md（分层）+ baselines/（入口、总览、core 报告）
├── workload/                    # rocketchip 的 C++ driver 集合与镜像
├── tools/                       # check_submodules.py + 调度审计工具
└── README.md / AGENTS.md / Makefile / pyproject.toml
```

分层职责与子模块的完整说明见 [`docs/repo-layout.md`](docs/repo-layout.md)。

## 克隆（必须 `--recursive`）

四个上游都是 git submodule（分别位于 `flows/fir2pyc`、`designs/rocket/rocketchip`、`workload/benchmarks`、`designs/boom/riscv-boom`），gitlink 已入库：

| 子模块 | URL | branch |
|---|---|---|
| `flows/fir2pyc` | https://github.com/CISArch/fir2pyc.git | `main` |
| `designs/rocket/rocketchip` | https://github.com/CISArch/rocketchip.git | `main` |
| `workload/benchmarks` | https://github.com/CISArch/pycircuit-benchmarks.git | `master` |
| `designs/boom/riscv-boom` | https://github.com/riscv-boom/riscv-boom.git | 固定提交，见 `designs/boom/spec.json` |

```bash
git clone --recursive https://github.com/CISArch/pyCircuitBaseline.git
# 已克隆但子模块为空时
git submodule update --init --recursive
```

不递归克隆会得到空的子模块目录，`make check` 会失败并打印上面的修复命令
（`make check-submodules` 可单独检查）。

## 依赖

- **Python ≥ 3.10**：`flows/tools/*` 使用 `zip(strict=True)`。Makefile 自动
  探测 `python3.12` → `python3.11` → `python3.10`，可用 `PY=<path>` 覆盖；
  `make venv-test` 会自动建 `.venv` 装 pytest。
- **python3.11**：`flows/fir2pyc` 依赖 `circt`，而 `circt` 只装在 3.11。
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


```

### rocketchip 入口

当前仓库没有可运行的 rocketchip 手写实现入口：原 `soc_vn` 设计与 `rocket_hand`
已移除（备份于工作区 `.work/`，git 历史仍可取回）。rocketchip 的 pyCircuit 生成路径
为 `designs/rocket/`（`build_rocket.sh`，需 firtool 1.62.0）。

### boom 入口

```bash
make boom-fir        # 设计源码 → BoomTrimHarness.stripped.fir（需 JDK 17 与 mill；也可用 BOOM_FIR 指定现成文件）
make boom-gold       # firtool → Verilator golden
make boom-build      # fir2pyc → pycc C++ 模型 + soc_run 驱动（需 fir2pyc PR #61，见 designs/boom/README.md）
make boom-verilog    # pycc Verilog 模型 + Verilator 驱动
RISCV_GCC=riscv64-unknown-elf-gcc flows/scripts/run_boom_bench_case.sh --bench coremark --with-golden
```

基准程序与 Rocket 基线相同（`workload/benchmarks` 的 dhrystone、coremark、mm、multiply、qsort、median），
`run_boom_bench_case.sh --bench <name>` 的输出格式同 `run_rocket_bench_case.sh`；细节与验证记录见
`designs/boom/README.md` 与 `docs/baselines/boom.md`。

### Rocket SoC 基准（双后端）

```bash
# 五条基准移植为 RV64（64KiB RAM 布局）；
# 不带 PYC_OPT_CORE 时默认走此路径（六条 case 同 DUT）
flows/scripts/run_bench_case.sh --bench coremark
```

基准自检经 `main` 返回值（0 = 通过）由 start.S 编码到两个固定 halt 地址
（0x80007F00 = pass / 0x80007E00 = fail），runner 轮询 commit PC 判定；
镜像预算 text ≤ 0x7D00、data+bss ≤ 0x6E00，由 link.ld 断言守卫。

CoreMark 默认 `ITERATIONS=4`（`PYC_OPT_BENCH_ITERATIONS` 可覆盖）：10 次迭代的
镜像在 C++ 后端 60 s 预算内只能跑完约一半。

## 入口与文档

- **Makefile**：`check` / `test` / `boom-fir` / `boom-gold` / `boom-build` / `boom-verilog` 等入口。
- **AGENTS.md**：库内开发规范（gate-first，语义改动落在 MLIR verifier/pass）。
- **docs/baselines/**：`boom.md`、`README.md`（索引）；`docs/pgo.md` 为 PGO 构建说明。

## License

沿用 pyCircuit 仓库的 `LICENSE`。

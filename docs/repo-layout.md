# 仓库分层与子模块

本仓库按**三层**组织：上游生成层（子模块）、本库设计层、流水线/验证层。
三层之间只有单向依赖：流水线调用设计，设计由上游生成或手写，上游只被引用、不被修改。

```
┌──────────────────────────────────────────────────────────────────────┐
│ 第 1 层：上游生成层（git submodule，只读引用，不改内容）               │
│                                                                      │
│   third_party/rocketchip   Chisel → FIRRTL 3.3.0 可复现生成入口       │
│                            （make fir → TestHarness.fir, sha256 b5b2…）│
│   third_party/fir2pyc      FIRRTL(.fir) → pyc textual MLIR 导入器     │
│                            （python3.11 + circt 1.62.0 + firtool 1.62.0）│
│   third_party/benchmarks   RV32/RV64 基准程序镜像源（master 分支）     │
└──────────────────────────────────────────────────────────────────────┘
                    │ 生成（P3 接入，当前未启用）
                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 第 2 层：本库设计层（designs/，核心交付物）                            │
│                                                                      │
│   designs/rocket/          生成入口（当前仅 README.md + spec.json 契约）│
│   designs/rocket_hand/     手写 rocketchip 实现（单周期 RV64IMA+Zicsr）│
│                            ← 本期（P2）所有流水线仍指向这里            │
│   designs/ibex_small/  designs/ibex_maxperf/  designs/cv32e40p/       │
│   designs/boom/  designs/rv32_benchmarks/  designs/XiangShan-pyc/     │
└──────────────────────────────────────────────────────────────────────┘
                    │ 被调用
                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 第 3 层：流水线与验证层（不含设计实现）                                │
│                                                                      │
│   flows/scripts/run_*.sh   生成/编译/对拍/性能入口                    │
│   flows/tools/             verify_* 对拍器、summarize_* 汇总器         │
│   tools/check_submodules.py 子模块一致性 + 环境自检（make check 内）   │
│   tests/                   pytest（设计模块 / 契约 / 等价）            │
│   docs/                    入口、分层、各 core 报告                    │
└──────────────────────────────────────────────────────────────────────┘
```

## 各层职责

| 层 | 目录 | 职责 | 谁可以改 |
|---|---|---|---|
| 上游生成层 | `third_party/*` | 提供 `.fir` 生成、FIRRTL 导入、基准镜像源 | **不可改**：只作为子模块引用，改动回到各自仓库 |
| 本库设计层 | `designs/*` | pyCircuit 设计（`build()` 入口）、tb、programs、驱动 | 本库改；`designs/rocket/` 由 fir2pyc 生成，**不手写** |
| 流水线层 | `flows/`、`tools/`、`tests/`、`Makefile`、`docs/` | 生成、编译、对拍、性能测量与文档 | 本库改 |

## 克隆必须 `--recursive`

三个上游都是 git submodule，gitlink 已入库。**不递归克隆会得到空的
`third_party/*` 目录**，此时 `make check` 会直接失败并打印修复命令。

```bash
# 首次克隆
git clone --recursive https://github.com/CISArch/pyCircuitBaseline.git

# 已克隆过、但忘了 --recursive（或子模块未初始化）
git submodule update --init --recursive

# 只想确认当前状态（不联网）
make check-submodules        # 或 python3 tools/check_submodules.py --no-remote
```

`make check` 中新增的子模块检查会校验：

1. `.gitmodules` 声明了三个子模块（路径 + url + branch）；
2. 子模块已初始化（`third_party/<name>` 存在且非空）；
3. index 里的 gitlink（mode 160000）与子模块工作树 HEAD 一致；
4. gitlink 与 `.gitmodules` 声明分支的**远端尖端**一致（离线时降级为告警）。

任何一项不满足都会打印 `git submodule update --init --recursive` 并让
`make check` 失败——子模块没初始化属于结构错误，不是环境缺项。

## 环境要求

| 项 | 要求 | 用在哪 | 缺失时 |
|---|---|---|---|
| Python | **≥ 3.10**（`zip(strict=True)`） | 全部 `flows/tools/*`、pytest | `make check` 硬失败 |
| python3.11 | 可用 | `third_party/fir2pyc`（`circt` 只装在 3.11） | 仅告警（本期构建不依赖） |
| `FIRTOOL` | 指向 **firtool 1.62.0** | fir2pyc 的 `emit`（内部 `firtool --parse-only`） | 仅告警（P3 才用） |
| pyCircuit 工具链 | `PYCC` / `PYC_COMPILER_ROOT` | 生成/编译/对拍 | 运行时报错 |

`python3.11` / `FIRTOOL` 在 P2 只做检查不阻塞，因为当前构建路径
（`designs/rocket_hand` + `run_soc_vn_case.sh`）不经过 fir2pyc；
P3 接入生成入口后它们才成为硬依赖。

## 与构建流水线的关系

**本期（P2）只改结构，不动构建流水线**：`flows/scripts/*.sh` 全部指向
`designs/rocket_hand/`，`run_soc_vn_case.sh` 等入口行为与改造前一致。
fir2pyc → `designs/rocket/` 的接入（`build_rocket.sh`、bench 变体）属于 **P3**。

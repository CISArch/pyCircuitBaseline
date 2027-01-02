# 仓库分层与子模块

本仓库按**三层**组织：上游生成层（子模块）、本库设计层、流水线/验证层。
三层之间只有单向依赖：流水线调用设计，设计由上游生成或手写，上游只被引用、不被修改。

```
┌──────────────────────────────────────────────────────────────────────┐
│ 第 1 层：上游生成层（git submodule，只读引用，不改内容）               │
│                                                                      │
│   designs/rocket/rocketchip   Chisel → FIRRTL 3.3.0 可复现生成入口       │
│                            （make fir → TestHarness.fir, sha256 b5b2…）│
│   flows/fir2pyc      FIRRTL(.fir) → pyc textual MLIR 导入器     │
│                            （python3.11 + circt 1.62.0 + firtool 1.62.0）│
│   workload/benchmarks   RV32/RV64 基准程序镜像源（master 分支）     │
└──────────────────────────────────────────────────────────────────────┘
                    │ 生成（P3 接入，当前未启用）
                    ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 第 2 层：本库设计层（designs/，核心交付物）                            │
│                                                                      │
│   designs/rocket/          生成入口（当前仅 README.md + spec.json 契约）│
│   designs/boom/                                                      │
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
| 上游层 | `flows/fir2pyc`、`designs/rocket/rocketchip`、`workload/benchmarks` | 提供 `.fir` 导入、`.fir` 生成、基准镜像源 | **不可改**：只作为子模块引用，改动回到各自仓库 |
| 本库设计层 | `designs/*` | pyCircuit 设计（`build()` 入口）、tb、programs、驱动 | 本库改；`designs/rocket/` 由 fir2pyc 生成，**不手写** |
| 流水线层 | `flows/`、`tools/`、`tests/`、`Makefile`、`docs/` | 生成、编译、对拍、性能测量与文档 | 本库改 |

## 克隆必须 `--recursive`

四个上游都是 git submodule，gitlink 已入库。**不递归克隆会得到空的
子模块目录**，此时 `make check` 会直接失败并打印修复命令。

```bash
# 首次克隆
git clone --recursive https://github.com/CISArch/pyCircuitBaseline.git

# 已克隆过、但忘了 --recursive（或子模块未初始化）
git submodule update --init --recursive

# 只想确认当前状态（不联网）
make check-submodules        # 或 python3 tools/check_submodules.py --no-remote
```

`make check` 中新增的子模块检查会校验：

1. `.gitmodules` 声明了四个子模块（路径 + url + branch；固定提交的子模块与所属设计的 spec.json 比对）；
2. 子模块已初始化（各自目录存在且非空）；
3. index 里的 gitlink（mode 160000）与子模块工作树 HEAD 一致；
4. gitlink 与 `.gitmodules` 声明分支的**远端尖端**一致（离线时降级为告警）。

任何一项不满足都会打印 `git submodule update --init --recursive` 并让
`make check` 失败——子模块没初始化属于结构错误，不是环境缺项。

## 环境要求

| 项 | 要求 | 用在哪 | 缺失时 |
|---|---|---|---|
| Python | **≥ 3.10**（`zip(strict=True)`） | 全部 `flows/tools/*`、pytest | `make check` 硬失败 |
| python3.11 | 可用 | `flows/fir2pyc`（`circt` 只装在 3.11） | 仅告警（本期构建不依赖） |
| `FIRTOOL` | 指向 **firtool 1.62.0** | fir2pyc 的 `emit`（内部 `firtool --parse-only`） | 仅告警（P3 才用） |
| pyCircuit 工具链 | `PYCC` / `PYC_COMPILER_ROOT` | 生成/编译/对拍 | 运行时报错 |

`python3.11` / `FIRTOOL` 在 `make check` 中只告警不阻塞（静态检查用不到它们）；
实际运行调用 fir2pyc 的构建脚本时仍然需要。

## 与构建流水线的关系

**当前状态**：rocketchip 手写实现（soc_vn / rocket_hand）已移除，相关入口不再存在。
fir2pyc → `designs/rocket/` 的接入（`build_rocket.sh`、bench 变体）属于 **P3**。

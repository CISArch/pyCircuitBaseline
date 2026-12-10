# AGENTS.md — pyCircuitBaseline 开发规范

本仓库是一个**独立的 CPU baseline 库**——基于 pyCircuit DSL 的 RISC-V CPU
核基线集合。以下规范适用于在本仓库内做任何改动。

## 定位与本仓库边界

- 本库**不含 pyCircuit 编译器**。`pycc`、`pycircuit` Python 包、runtime C++ 头
  是外部依赖，通过 `PYC_COMPILER_ROOT` / `PYCC` 环境变量指向一个已构建的
  pyCircuit checkout（见 `flows/scripts/lib.sh`）。
- 本库存放的是 **CPU baseline** 内容：多颗 core 的设计/参考模型、对拍与性能
  工具、测试、文档，以及把这些跑起来所必需的编译器改动（`compiler-deps/`）。

## 目录职责

- `third_party/` — 三个 git submodule，**只读引用，不改内容**：`fir2pyc`
  （.fir → pyc MLIR 导入器，main）、`rocketchip`（Chisel → FIRRTL 3.3.0 生成
  入口，main）、`benchmarks`（基准镜像源，master）。改动回各自仓库。
- `designs/` — CPU core 的 pyCircuit 设计（`build()` 入口）+ tb + programs +
  tools。**核心交付物**，改动需保留 `build()` 公共 API。
  含四颗 core：ibex_small / ibex_maxperf / cv32e40p / rocketchip，另含 imported
  baseline boom（boom-template v4 MediumBoomTrim，经 fir2pyc 从 FIRRTL 导入）。
- `designs/rocket/` — **生成入口**：由 fir2pyc 从 `third_party/rocketchip`
  生成（`spec.json` 是契约；`build_rocket.sh` 与 bench 变体属 P3）。
  **不手写实现**，当前只有 `README.md` + `spec.json`。
- `designs/rocket_hand/` — rocketchip 的**手写实现**（单周期 RV64IMA+Zicsr，
  源自 pyCircuit-rocketchip 9252d09）。本期（P2）`flows/scripts/*.sh` 全部指向这里。
- `flows/scripts/run_*.sh` — 生成/编译/对拍/性能入口；统一 `source lib.sh`，用
  `pyc_find_pycc` 与 `pyc_pythonpath` 定位工具链。
- `flows/tools/verify_*.py`、`summarize_*.py` — 对拍器与性能汇总器（纯 Python）。
- `tests/` — pytest 测试。
- `compiler-deps/` — 该分支对 pyCircuit 编译器的**必要改动参考**（`pyc-check-cpu-contract`
  pass、`pyc_bits.hpp` 的 `slt`、`jit.py` 移位、`pycc.cpp`/CMake 注册等）。**只读参考**，
  实际改动需回到 pyCircuit checkout 应用。
- `tools/check_submodules.py` — 子模块一致性 + 环境自检，已接入 `make check`。

## 子模块与环境

- 克隆必须递归：`git clone --recursive`，或 `git submodule update --init --recursive`。
  子模块为空时 `make check` 会失败并打印该修复命令。
- 子模块只作为引用：**不要**在 `third_party/*` 内改文件、不要顺手 commit 子模块指针
  （除非专门升级版本，需在 PR 里写明 SHA 变化）。
- 生成路径（P3 起）：`third_party/rocketchip` → `make fir` →
  `third_party/fir2pyc` → `designs/rocket`。fir2pyc 需要 **python3.11**
  （`circt` 只装在 3.11）与 **`FIRTOOL` = firtool 1.62.0**；
  `make check` 检查但只告警，不阻塞（本期构建不依赖）。
- 分层与职责全图见 `docs/repo-layout.md`。

## 开发规则（沿用 pyCircuit 仓库内规则）

1. **Gate-first**：改任何语义前，先加/扩展 MLIR verifier 或 pass（CPU 契约走
   `pyc-check-cpu-contract`）。禁止仅在后端（C++/Verilog emitter）打语义补丁。
2. 语义改动必须落在 dialect + MLIR pass 中；`compiler-deps/` 里的改动只在
   pyCircuit checkout 中落地并回归。
3. 设计模型改动后，跑对拍（`flows/tools/verify_*.py`）确认 generated C++ 与
   Verilator 及参考模型一致，再更新 `docs/baselines/*.md` 中的数字。

## 常用入口

```bash
make check          # 语法 + 纯 Python 工具自检 + 子模块/环境检查（无需编译器）
make check-submodules  # 只查 third_party 子模块一致性与环境（python3.11 / FIRTOOL）
make test           # pytest（纯 Python 部分）
make test-contract  # CPU 契约 verifier pytest（需 pycc）
make run            # 跑一颗 core 的生成/编译/对拍（需 PYC_COMPILER_ROOT）
make boom-dhry      # imported BOOM 的 Dhrystone 一条龙（需 PYCC / FIR2PYC_ROOT）
flows/scripts/run_soc_vn_case.sh   # soc_vn 双后端 Dhrystone case（C++ + Verilator，AUTO_PERF_RESULT）
```

## 提交流程

- 改动前先跑 `make check`；涉及设计/工具改动，补对应 pytest。
- 新增或调整对拍/性能入口时，同步更新 `README.md` 与本文件的目录说明。
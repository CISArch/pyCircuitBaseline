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

- `designs/` — CPU core 的 pyCircuit 设计（`build()` 入口）+ tb + programs +
  tools。**核心交付物**，改动需保留 `build()` 公共 API。
  含四颗 core：ibex_small / ibex_maxperf / cv32e40p / rocketchip（单周期 RV64IMA+Zicsr，源自 pyCircuit-rocketchip 9252d09），另含 imported baseline boom（boom-template v4 MediumBoomTrim，经 fir2pyc 从 FIRRTL 导入）。
- `flows/scripts/run_*.sh` — 生成/编译/对拍/性能入口；统一 `source lib.sh`，用
  `pyc_find_pycc` 与 `pyc_pythonpath` 定位工具链。
- `flows/tools/verify_*.py`、`summarize_*.py` — 对拍器与性能汇总器（纯 Python）。
- `tests/` — pytest 测试。
- `compiler-deps/` — 该分支对 pyCircuit 编译器的**必要改动参考**（`pyc-check-cpu-contract`
  pass、`pyc_bits.hpp` 的 `slt`、`jit.py` 移位、`pycc.cpp`/CMake 注册等）。**只读参考**，
  实际改动需回到 pyCircuit checkout 应用。

## 开发规则（沿用 pyCircuit 仓库内规则）

1. **Gate-first**：改任何语义前，先加/扩展 MLIR verifier 或 pass（CPU 契约走
   `pyc-check-cpu-contract`）。禁止仅在后端（C++/Verilog emitter）打语义补丁。
2. 语义改动必须落在 dialect + MLIR pass 中；`compiler-deps/` 里的改动只在
   pyCircuit checkout 中落地并回归。
3. 设计模型改动后，跑对拍（`flows/tools/verify_*.py`）确认 generated C++ 与
   Verilator 及参考模型一致，再更新 `docs/baselines/*.md` 中的数字。

## 常用入口

```bash
make check          # 语法 + 纯 Python 工具自检（无需编译器）
make test           # pytest（纯 Python 部分）
make test-contract  # CPU 契约 verifier pytest（需 pycc）
make run            # 跑一颗 core 的生成/编译/对拍（需 PYC_COMPILER_ROOT）
make boom-dhry      # imported BOOM 的 Dhrystone 一条龙（需 PYCC / FIR2PYC_ROOT）
flows/scripts/run_soc_vn_case.sh   # soc_vn 双后端 Dhrystone case（C++ + Verilator，AUTO_PERF_RESULT）
```

## 提交流程

- 改动前先跑 `make check`；涉及设计/工具改动，补对应 pytest。
- 新增或调整对拍/性能入口时，同步更新 `README.md` 与本文件的目录说明。
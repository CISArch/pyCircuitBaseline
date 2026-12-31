# AGENTS.md — pyCircuitBaseline 开发规范

本仓库是一个**独立的 CPU baseline 库**——基于 pyCircuit DSL 的 RISC-V CPU
核基线集合。以下规范适用于在本仓库内做任何改动。

## 定位与本仓库边界

- 本库**不含 pyCircuit 编译器**。`pycc`、`pycircuit` Python 包、runtime C++ 头
  是外部依赖，通过 `PYC_COMPILER_ROOT` / `PYCC` 环境变量指向一个已构建的
  pyCircuit checkout（见 `flows/scripts/lib.sh`）。
- 本库存放的是 **CPU baseline** 内容：多颗 core 的设计/参考模型、对拍与性能
  工具、测试、文档。编译器改动不在此存放快照：已进 pyCircuit 分支的引用分支，
  未进分支的以补丁形式挂在对应设计下。

## 目录职责

- 四个 git submodule 各自放在消费它的目录下，**只读引用，不改内容**：`flows/fir2pyc`
  （.fir → pyc MLIR 导入器，main）、`rocketchip`（Chisel → FIRRTL 3.3.0 生成
  入口，main）、`benchmarks`（基准镜像源，master）、`designs/boom/riscv-boom`
  （上游 BOOM 源码，固定提交）。改动回各自仓库。
- `designs/` — CPU core 的 pyCircuit 设计（`build()` 入口）+ tb + programs +
  tools。**核心交付物**，改动需保留 `build()` 公共 API。
  含 imported baseline boom（boom-template v4 MediumBoomTrim，经 fir2pyc 从 FIRRTL
  导入）与 rocketchip 的生成入口（见下条）。
- `designs/rocket/` — **生成入口**：由 fir2pyc 从 `designs/rocket/rocketchip`
  生成（`spec.json` 是契约；`build_rocket.sh` 与 bench 变体属 P3）。
  **不手写实现**，当前只有 `README.md` + `spec.json`。
- `flows/scripts/run_*.sh` — 生成/编译/对拍/性能入口；统一 `source lib.sh`，用
  `pyc_find_pycc` 与 `pyc_pythonpath` 定位工具链。
- `flows/tools/verify_*.py`、`summarize_*.py` — 对拍器与性能汇总器（纯 Python）。
- `tests/` — pytest 测试。
- 编译器改动 — 本库**不保留编译器源码快照**（原 `compiler-deps/` 已移除）。本库依赖的
  编译器改动 `pyc-check-cpu-contract` pass（含 `Passes.h` 声明、CMake 与
  `pycc.cpp` 注册）在 pyCircuit 分支 `riscv_cpu_demo_impl`（尖端 `f7a1020e`）。要用到时
  回到 pyCircuit checkout 应用并回归。
- `tools/check_submodules.py` — 子模块一致性 + 环境自检，已接入 `make check`。

## 子模块与环境

- 克隆必须递归：`git clone --recursive`，或 `git submodule update --init --recursive`。
  子模块为空时 `make check` 会失败并打印该修复命令。
- 子模块只作为引用：**不要**在四个子模块目录内改文件、不要顺手 commit 子模块指针
  （除非专门升级版本，需在 PR 里写明 SHA 变化）。
- 生成路径（P3 起）：`designs/rocket/rocketchip` → `make fir` →
  `flows/fir2pyc` → `designs/rocket`。fir2pyc 需要 **python3.11**
  （`circt` 只装在 3.11）与 **`FIRTOOL` = firtool 1.62.0**；
  `make check` 检查但只告警，不阻塞（本期构建不依赖）。
- 分层与职责全图见 `docs/repo-layout.md`。
- BOOM 设计的 FIRRTL 由 `flows/scripts/build_boom_fir.sh`（`make boom-fir`）生成：把
  `designs/boom/riscv-boom` 与 `designs/boom/scala` 对着 `designs/boom/spec.json` 固定的
  rocket-chip 版本编译并展开，再经 `designs/boom/scripts/strip_fir.py` 去掉 printf / assert；
  生成结果按 spec.json 的 sha256 校验。需要 JDK 17 与 mill；`BOOM_FIR` 可指定现成文件。
- BOOM 基准走 `flows/scripts/run_boom_bench_case.sh --bench <name>`：镜像与 Rocket 基准同取自
  `workload/benchmarks`（`lib.sh` 的 `pyc_build_bench_image`），由 `designs/boom/tools/bench_image.py`
  改写成 BOOM 驱动可加载的形式，各后端在时间预算内运行并输出 `AUTO_PERF_RESULT`。
- BOOM 流程（`flows/scripts/build_boom.sh`）要求含 fir2pyc PR #61 的 fir2pyc（字节 lane 按向量下标
  命名）：先取 `FIR2PYC_DIR`，其次含该改动的 `flows/fir2pyc`，否则按 `designs/boom/spec.json` 固定的
  版本检出到 `.pycircuit_out/boom/fir2pyc`。`flows/fir2pyc` 暂时停在 b0e4e58：fir2pyc main（682c22c）
  让 Rocket bench 模型在 pycc 报 `PYC944 duplicate memory name in module`（`DCacheDataArray` 的字节
  lane 在 `async_mem_nm` 与 `sync_mem_nm` 上同名），且 Rocket 驱动按旧顺序取 lane；fir2pyc 修好后再
  升级子模块并同步修改 `designs/rocket/tools` 的 `driver_bench.cpp` 与 `tb_rocket_bench.cpp`。

## 开发规则（沿用 pyCircuit 仓库内规则）

1. **Gate-first**：改任何语义前，先加/扩展 MLIR verifier 或 pass（CPU 契约走
   `pyc-check-cpu-contract`）。禁止仅在后端（C++/Verilog emitter）打语义补丁。
2. 语义改动必须落在 dialect + MLIR pass 中；`designs/*/patches/` 里的编译器
   补丁只在 pyCircuit checkout 中落地并回归。
3. 设计模型改动后，跑对拍（`flows/tools/verify_*.py`）确认 generated C++ 与
   Verilator 及参考模型一致，再更新 `docs/baselines/*.md` 中的数字。

## 常用入口

```bash
make check          # 语法 + 纯 Python 工具自检 + 子模块/环境检查（无需编译器）
make check-submodules  # 只查子模块一致性与环境（python3.11 / FIRTOOL）
make test           # pytest（纯 Python 部分）
make boom-fir       # BOOM 设计 FIRRTL（JDK 17 + mill；结果按 designs/boom/spec.json 校验）
make boom-gold boom-build boom-verilog  # imported BOOM 三模型（需 PYC_COMPILER_ROOT / FIRTOOL）
```

## 提交流程

- 改动前先跑 `make check`；涉及设计/工具改动，补对应 pytest。
- 新增或调整对拍/性能入口时，同步更新 `README.md` 与本文件的目录说明。

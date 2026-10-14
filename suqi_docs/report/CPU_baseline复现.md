# CPU baseline 复现索引

本文是第一阶段三个 CPU baseline 的代码、版本、复现命令和已验证结果索引。
详细机器合同、原始性能数据和限制以 `docs/baselines/` 的正式报告为准。

## 分支与范围

- `origin/suqi0821`（当前开发分支，`e66e6dc`）包含 Ibex-small、Ibex-maxperf、CV32E40P 三颗 core。
- `origin/main`（`28eef08`）按当时的同步范围只包含 Ibex-small；其 `temp/main-ibex-main` 是隔离 worktree，不是代码的唯一位置。
- `temp/ibex-official`、`temp/cv32e40p-official` 是运行时拉取的官方 RTL checkout；项目只提交 wrapper、harness 和版本锁定，不复制上游 RTL。

三个 baseline 都有四个可执行版本：同一 pyCircuit graph 生成的 C++、同一 graph 生成的 Verilog/Verilator、独立手写 C++，以及固定版本的官方 RTL/Verilator。前两个版本共享同一语义图，完整退休 bundle 必须逐条相等。

## Ibex-small

| 项目 | 位置 / 固定版本 |
|---|---|
| pyCircuit graph（C++、Verilog 共用） | [`designs/baselines/ibex_small/ibex_small.py`](../../designs/baselines/ibex_small/ibex_small.py)：2-stage、RV32IMC + checked Zicsr profile。|
| 双后端 harness / 程序 | [`tb/`](../../designs/baselines/ibex_small/tb)、[`programs/`](../../designs/baselines/ibex_small/programs)、[`tools/`](../../designs/baselines/ibex_small/tools)。|
| 手写 C++ | [`handwritten/ibex_small_handwritten.hpp`](../../designs/baselines/ibex_small/handwritten/ibex_small_handwritten.hpp)。|
| 官方 RTL wrapper | [`official/`](../../designs/baselines/ibex_small/official)，lowRISC Ibex `7b5df75a041affe56e8c235260f98a09b3319008`，named config `small`。|
| 实现历史 | 原始 baseline：`849cac3`～`33d9941`；main 的独立迁移与实测：`78063a5`～`28eef08`。|

初步验证：generated C++、generated Verilator、手写 C++ 在 7 个程序上完整退休 bundle 与周期精确一致；`perf_mix N=64` 为 588 条退休、1,949 cycles。官方 RTL 的 RVFI lane 对相同退休 workload 检查指令、PC、写回、访存和 EBREAK；官方与 pyCircuit 是不同微架构，不要求周期相等。

性能正式记录中，generated Verilator / generated C++ 为 2.549×，handwritten / generated C++ 为 28.380×，official same-workload / generated C++ 为 6.939×。

```bash
# pyCircuit 双后端七程序 suite
PYC_GATE_RUN_ID=ibex-small-repro \
  bash flows/scripts/run_ibex_small_suite.sh

# generated C++ / Verilator / 手写 C++ 三模型对照
PYC_GATE_RUN_ID=ibex-small-hand-repro \
  bash flows/scripts/run_ibex_handwritten_comparison.sh

# 官方 RTL 对照；首次运行会建立固定 Ibex checkout 和 FuseSoC 环境
PYC_GATE_RUN_ID=ibex-small-official-repro \
  bash flows/scripts/run_ibex_official_comparison.sh
```

## Ibex-maxperf

| 项目 | 位置 / 固定版本 |
|---|---|
| pyCircuit graph profile | [`designs/baselines/ibex_maxperf/ibex_maxperf.py`](../../designs/baselines/ibex_maxperf/ibex_maxperf.py)：3-stage + WB profile。它特化共享的 [`ibex_small.py`](../../designs/baselines/ibex_small/ibex_small.py)，不复制 ISA 语义。|
| 双后端 harness / 程序 | [`designs/baselines/ibex_maxperf/tb/`](../../designs/baselines/ibex_maxperf/tb)，程序与 memory harness 复用 Ibex-small。|
| 手写 C++ | [`handwritten/ibex_maxperf_handwritten.hpp`](../../designs/baselines/ibex_maxperf/handwritten/ibex_maxperf_handwritten.hpp)。|
| 官方 RTL wrapper | [`official/`](../../designs/baselines/ibex_maxperf/official)，lowRISC Ibex `7b5df75a041affe56e8c235260f98a09b3319008`，named config `maxperf`。|
| 实现历史 | `4358f8c` 先加入 profile contract gate；`343a00d` 完成四模型 reference。|

初步验证：generated C++、generated Verilator、手写 C++ 在同样 7 个程序上完整 bundle/cycle 精确一致；`perf_mix N=64` 为 588 条退休、1,822 cycles。官方 lane 的 588 条退休记录经 `0x80` PC offset 归一化后一致，官方最终周期为 722。

性能正式记录中，generated Verilator / generated C++ 为 3.514×，handwritten / generated C++ 为 20.883×，official same-workload / generated C++ 为 7.861×。

```bash
# 首次运行前：maxperf 复用 small 官方 checkout 与 FuseSoC 环境
PYC_GATE_RUN_ID=ibex-official-bootstrap \
  bash flows/scripts/run_ibex_official_comparison.sh

# 四模型、七程序、官方 RTL 与性能矩阵
PYC_GATE_RUN_ID=ibex-maxperf-repro \
PYC_IBEX_MAXPERF_COMPARE_ITERATIONS=20000 \
PYC_IBEX_MAXPERF_COMPARE_REPEATS=5 \
  bash flows/scripts/run_ibex_maxperf_comparison.sh
```

## CV32E40P

| 项目 | 位置 / 固定版本 |
|---|---|
| pyCircuit graph profile | [`designs/baselines/cv32e40p/cv32e40p.py`](../../designs/baselines/cv32e40p/cv32e40p.py)：4-stage + OBI profile；同样特化共享 [`ibex_small.py`](../../designs/baselines/ibex_small/ibex_small.py)。|
| 双后端 harness / 程序 | [`tb/`](../../designs/baselines/cv32e40p/tb)，程序和 deterministic memory harness 复用 Ibex-small。|
| 手写 C++ | [`handwritten/cv32e40p_handwritten.hpp`](../../designs/baselines/cv32e40p/handwritten/cv32e40p_handwritten.hpp)。|
| 官方 RTL wrapper | [`official/`](../../designs/baselines/cv32e40p/official)，OpenHW `cv32e40p_v1.8.3` / `360d272898d81806be3377193870dbf83a3ea79f`。|
| 实现历史 | `4358f8c` 加入 profile gate；`f5af222` 完成四模型实现；`10b9b6f` 发布结果。|

初步验证：generated C++、generated Verilator、手写 C++ 在 7 个程序上完整 bundle/cycle 精确一致；`perf_mix N=64` 为 588 条退休、1,823 cycles。官方 v1.8.3 lane 验证 588 条 retirement 的顺序、PC、指令/长度、终止 trap 和 memory signature，最终 785 cycles；它没有可直接用于 Verilator 热路径的完整综合 RVFI，因此不宣称官方 lane 的逐条写回/访存 payload 等价。

性能正式记录中，generated Verilator / generated C++ 为 4.536×，handwritten / generated C++ 为 17.942×，official same-workload / generated C++ 为 5.892×。

```bash
# 官方 checkout 必须精确匹配 tag 和 commit
git clone --branch cv32e40p_v1.8.3 --single-branch \
  https://github.com/openhwgroup/cv32e40p.git temp/cv32e40p-official

# 四模型、七程序、官方 RTL 与性能矩阵
PYC_GATE_RUN_ID=cv32e40p-repro \
PYC_CV32E40P_COMPARE_ITERATIONS=100000 \
PYC_CV32E40P_COMPARE_REPEATS=5 \
PYC_CV32E40P_SMOKE_ITERATIONS=64 \
  bash flows/scripts/run_cv32e40p_comparison.sh
```

## 报告、合同与产物

| 内容 | 位置 |
|---|---|
| 三颗 core 的状态、边界和横向性能结论 | [`docs/baselines/overview.md`](../../docs/baselines/overview.md) |
| Ibex-small 结果、合同、实现、手写与官方说明 | [`docs/baselines/ibex-small.md`](../../docs/baselines/ibex-small.md) |
| Ibex-maxperf 结果与合同 | [`docs/baselines/ibex-maxperf.md`](../../docs/baselines/ibex-maxperf.md) |
| CV32E40P 结果与合同 | [`docs/baselines/cv32e40p.md`](../../docs/baselines/cv32e40p.md) |
| C model 综合 profile、寄存器堆与成本归因 | [`docs/baselines/c-model-profile.md`](../../docs/baselines/c-model-profile.md) |

脚本的正式证据会写入 `.pycircuit_out/baselines/<core>-comparison/<run-id>/`；其中有 `summary.json`、原始 trace、等价性摘要、性能逐轮日志、环境信息和 build log。该目录及 `temp/` 都是可重建产物，按约定不提交。

性能数字只在同一 core、同一正式 run 的模型之间比较；不同 core 使用的迭代数、绑核和主机负载不同，不能把绝对 cycles/s 横向当作缩放结论。

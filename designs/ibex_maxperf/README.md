# Ibex-maxperf 基线

本目录是第一阶段第二颗 CPU baseline，固定到 lowRISC Ibex commit
`7b5df75a041affe56e8c235260f98a09b3319008` 的 `maxperf` 配置。它包含四个
可执行 lane：同一 pyCircuit graph 生成的 C++ 与 Verilog、独立手写 C++，以及
官方 RTL 经 Verilator 编译的模型。

## 文件

| 路径 | 作用 |
|---|---|
| `ibex_maxperf.py` | 把共享 Ibex graph 固定为 maxperf JIT profile，并导出 `ibex_maxperf` top |
| `../ibex_small/ibex_small.py` | pyCircuit 唯一语义源；maxperf specialization 在此定义 WB、M 延迟、总线和退休行为 |
| `tb/` | generated C++ 与 generated Verilator 的共用 harness adapter |
| `handwritten/` | allocation-free、周期精确的独立手写 C++ profile 和 adapter |
| `official/` | 官方 lowRISC RTL 的 maxperf wrapper、FuseSoC core 和 RVFI harness |
| `flows/scripts/run_ibex_maxperf.sh` | 单程序双后端 gate |
| `flows/scripts/run_ibex_maxperf_comparison.sh` | 七程序三路周期等价、官方 RVFI 对照和四模型性能矩阵 |

裸机程序、memory image 格式和基础 harness 与 Ibex-small 共用，位于
`designs/baselines/ibex_small/programs`、`tools` 和 `tb/ibex_harness.hpp`。

## 冻结范围

- 三阶段、顺序、单发射，显式 WB 级；
- Branch Target ALU 组合目标路径；
- low `MUL` 一执行周期，`MULH*` 两执行周期，迭代 DIV/REM；
- RV32I、RV32M、Zca 和 checked Zicsr 测试范围；
- `ibex-simple-v1` 指令/数据接口；
- XFER-OBS `LC-COMMIT-BUNDLE-V2`。

官方 named config 还启用 Zcb/Zcmp。官方 lane 保留该完整参数；当前 pyCircuit/
手写 lane 的可执行 ISA 合同只覆盖公共 `RV32IMC_Zicsr`（其中 C 为 Zca），未覆盖
的 Zcb/Zcmp 编码按非法指令处理。这个边界不会影响当前结构/perf workload，且在
报告中单独列为后续 ISA-compliance 工作，不能据此宣称完整 Ibex ISA 验证。

## 复现

```bash
PYC_GATE_RUN_ID=ibex-maxperf-repro \
PYC_IBEX_MAXPERF_COMPARE_ITERATIONS=20000 \
PYC_IBEX_MAXPERF_COMPARE_REPEATS=5 \
PYC_IBEX_BENCH_CPU=0 \
  bash flows/scripts/run_ibex_maxperf_comparison.sh
```

最终实现、正确性和性能数据见
[`docs/baselines/ibex-maxperf.md`](../../../docs/baselines/ibex-maxperf.md)，
机器合同见
[`docs/baselines/ibex-maxperf.md`](../../../docs/baselines/ibex-maxperf.md)。
